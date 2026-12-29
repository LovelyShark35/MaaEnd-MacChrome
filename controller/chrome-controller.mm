#import <Foundation/Foundation.h>
#include "maa-plugin-abi.h"

#include <arpa/inet.h>
#include <chrono>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <fcntl.h>
#include <initializer_list>
#include <memory>
#include <mutex>
#include <poll.h>
#include <spawn.h>
#include <string>
#include <sys/socket.h>
#include <sys/wait.h>
#include <thread>
#include <unistd.h>
#include <vector>

extern char** environ;

namespace {
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
using Bytes = std::vector<uint8_t>;
constexpr uint32_t maxReplySize = 8 * 1024 * 1024;

void report(const char* message)
{
    fprintf(stderr, "MaaEnd Chrome: %s\n", message);
}

struct Runtime {
    void* handle = nullptr;
    MaaBool (*setString)(MaaStringBuffer*, const char*) = nullptr;
    MaaBool (*setImage)(MaaImageBuffer*, uint8_t*, MaaSize) = nullptr;
    MaaBool (*resize)(MaaImageBuffer*, int32_t, int32_t) = nullptr;
    int32_t (*width)(const MaaImageBuffer*) = nullptr;
    int32_t (*height)(const MaaImageBuffer*) = nullptr;

    ~Runtime() { if (handle) dlclose(handle); }

    bool open(NSString* pluginDirectory)
    {
        NSString* path = [[pluginDirectory stringByDeletingLastPathComponent]
            stringByAppendingPathComponent:@"maafw/libMaaFramework.dylib"];
        handle = dlopen(path.fileSystemRepresentation, RTLD_NOW | RTLD_LOCAL | RTLD_NOLOAD);
        void* scope = handle ? handle : RTLD_DEFAULT;
        setString = reinterpret_cast<decltype(setString)>(dlsym(scope, "MaaStringBufferSet"));
        setImage = reinterpret_cast<decltype(setImage)>(dlsym(scope, "MaaImageBufferSetEncoded"));
        resize = reinterpret_cast<decltype(resize)>(dlsym(scope, "MaaImageBufferResize"));
        width = reinterpret_cast<decltype(width)>(dlsym(scope, "MaaImageBufferWidth"));
        height = reinterpret_cast<decltype(height)>(dlsym(scope, "MaaImageBufferHeight"));
        return setString && setImage && resize && width && height;
    }
};

class Controller {
public:
    Runtime runtime;
    std::string node, bridge, config;
    std::mutex mutex;
    bool connected = false;

    ~Controller() { stop(); }

    bool start()
    {
        int pair[2];
        if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair) != 0) return false;
        // Reserve descriptors above stderr so that the spawn actions never overlap.
        socket = fcntl(pair[0], F_DUPFD_CLOEXEC, 3);
        int child = fcntl(pair[1], F_DUPFD_CLOEXEC, 3);
        close(pair[0]);
        close(pair[1]);
        int yes = 1;
        if (socket < 0 || child < 0 ||
            setsockopt(socket, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes)) != 0 ||
            fcntl(socket, F_SETFL, O_NONBLOCK) != 0) {
            if (child >= 0) close(child);
            stop();
            return false;
        }

        posix_spawn_file_actions_t actions;
        int error = posix_spawn_file_actions_init(&actions);
        if (!error) {
            error = posix_spawn_file_actions_adddup2(&actions, child, STDIN_FILENO);
            if (!error) error = posix_spawn_file_actions_adddup2(&actions, child, STDOUT_FILENO);
            if (!error) error = posix_spawn_file_actions_addclose(&actions, child);
            char* argv[] = {node.data(), bridge.data(), config.data(), nullptr};
            if (!error) error = posix_spawn(&pid, argv[0], &actions, nullptr, argv, environ);
            posix_spawn_file_actions_destroy(&actions);
        }
        close(child);
        if (error) {
            pid = -1;
            report(strerror(error));
            stop();
            return false;
        }
        return true;
    }

    void stop()
    {
        connected = false;
        if (socket >= 0) {
            close(socket);
            socket = -1;
        }
        if (pid <= 0) return;
        // EOF gives the bridge a chance to release held keys and mouse buttons.
        for (int attempt = 0; attempt < 30; ++attempt) {
            pid_t status = waitpid(pid, nullptr, WNOHANG);
            if (status == pid || (status < 0 && errno == ECHILD)) {
                pid = -1;
                return;
            }
            std::this_thread::sleep_for(50ms);
        }
        kill(pid, SIGKILL);
        while (waitpid(pid, nullptr, 0) < 0 && errno == EINTR) {}
        pid = -1;
    }

    bool request(const char* operation, std::initializer_list<int32_t> args = {}, Bytes* output = nullptr)
    {
        std::string line = std::string("{\"op\":\"") + operation + "\",\"args\":[";
        for (int32_t arg : args) {
            if (line.back() != '[') line += ',';
            line += std::to_string(arg);
        }
        line += "]}\n";

        uint32_t length = 0;
        const auto deadline = Clock::now() + 12s;
        if (!transfer(line.data(), line.size(), true, deadline) ||
            !transfer(&length, sizeof(length), false, deadline)) return protocolError();
        length = ntohl(length);
        if (!length || length > maxReplySize) return protocolError();

        Bytes response(length);
        if (!transfer(response.data(), response.size(), false, deadline)) return protocolError();
        if (response.front() == 0) {
            report(std::string(response.begin() + 1, response.end()).c_str());
            return false;
        }
        if (response.front() != 1) return protocolError();
        if (output) output->assign(response.begin() + 1, response.end());
        return true;
    }

private:
    int socket = -1;
    pid_t pid = -1;

    bool transfer(void* ptr, size_t size, bool writing, Clock::time_point deadline)
    {
        auto* buffer = static_cast<uint8_t*>(ptr);
        while (size) {
            const auto remaining = std::chrono::duration_cast<std::chrono::milliseconds>(deadline - Clock::now());
            if (remaining <= 0ms) return false;
            pollfd fd = {socket, static_cast<short>(writing ? POLLOUT : POLLIN), 0};
            const int ready = poll(&fd, 1, static_cast<int>(remaining.count()));
            if (ready < 0 && errno == EINTR) continue;
            if (ready <= 0) return false;
            const ssize_t count = writing ? write(socket, buffer, size) : read(socket, buffer, size);
            if (count < 0 && (errno == EINTR || errno == EAGAIN)) continue;
            if (count <= 0) return false;
            buffer += count;
            size -= count;
        }
        return true;
    }

    bool protocolError()
    {
        report("桥接进程断开、超时或返回了无效消息");
        stop();
        return false;
    }
};

template<class Callback>
MaaBool withController(void* state, Callback callback) noexcept
{
    try {
        auto& controller = *static_cast<Controller*>(state);
        std::lock_guard lock(controller.mutex);
        return callback(controller);
    } catch (const std::exception& error) {
        report(error.what());
        return false;
    } catch (...) {
        report("控制器内部错误");
        return false;
    }
}

MaaBool command(void* state, const char* operation, std::initializer_list<int32_t> args = {}) noexcept
{
    return withController(state, [&](Controller& c) { return c.connected && c.request(operation, args); });
}

const MaaCustomControllerCallbacks callbacks = {
    .connect = [](void* state) -> MaaBool {
        return withController(state, [](Controller& c) {
            c.stop();
            c.connected = c.start() && c.request("connect");
            if (!c.connected) c.stop();
            return c.connected;
        });
    },
    .connected = [](void* state) -> MaaBool {
        return withController(state, [](Controller& c) { return c.connected; });
    },
    .request_uuid = [](void* state, MaaStringBuffer* buffer) -> MaaBool {
        return withController(state, [&](Controller& c) { return c.runtime.setString(buffer, "MaaEnd Chrome"); });
    },
    .get_features = [](void*) -> uint64_t { return 0; },
    .start_app = nullptr,
    .stop_app = nullptr,
    .screencap = [](void* state, MaaImageBuffer* buffer) -> MaaBool {
        return withController(state, [&](Controller& c) {
            Bytes image;
            if (!c.connected || !c.request("capture", {}, &image) || image.empty() ||
                !c.runtime.setImage(buffer, image.data(), image.size())) return false;
            const auto height = c.runtime.height(buffer);
            if (c.runtime.width(buffer) != 1280 || height < 684 || height > 780) {
                report("截图尺寸与云游戏视口不匹配");
                return false;
            }
            return height == 720 || c.runtime.resize(buffer, 1280, 720);
        });
    },
    .click = [](int32_t x, int32_t y, void* state) { return command(state, "click", {x, y}); },
    .swipe = [](int32_t x, int32_t y, int32_t endX, int32_t endY, int32_t ms, void* state) {
        return command(state, "swipe", {x, y, endX, endY, ms});
    },
    .touch_down = [](int32_t contact, int32_t x, int32_t y, int32_t, void* state) {
        return command(state, "touchDown", {contact, x, y});
    },
    .touch_move = [](int32_t contact, int32_t x, int32_t y, int32_t, void* state) {
        return command(state, "touchMove", {contact, x, y});
    },
    .touch_up = [](int32_t contact, void* state) { return command(state, "touchUp", {contact}); },
    .click_key = [](int32_t key, void* state) { return command(state, "clickKey", {key}); },
    .input_text = nullptr,
    .key_down = [](int32_t key, void* state) { return command(state, "keyDown", {key}); },
    .key_up = [](int32_t key, void* state) { return command(state, "keyUp", {key}); },
    .scroll = [](int32_t x, int32_t y, void* state) { return command(state, "scroll", {x, y}); },
    // MapNavigator turns the camera through relative move; the bridge turns the
    // delta into a mouse move so the pointer-locked page sees it.
    .relative_move = [](int32_t dx, int32_t dy, void* state) {
        return command(state, "relativeMove", {dx, dy});
    },
    .shell = nullptr,
    .inactive = [](void* state) { return command(state, "inactive"); },
    .get_info = nullptr,
};
}

#define EXPORT extern "C" __attribute__((visibility("default")))

EXPORT uint32_t GetApiVersion() noexcept { return 1; }

EXPORT MaaBool CreateCustomController(const char* config, MaaCustomControllerPluginInstance* instance) noexcept
{
    if (!config || !instance) return false;
    @autoreleasepool {
        try {
            NSData* json = [NSData dataWithBytes:config length:strlen(config)];
            id parsed = [NSJSONSerialization JSONObjectWithData:json options:0 error:nullptr];
            if (![parsed isKindOfClass:[NSDictionary class]]) return false;
            NSDictionary* options = parsed;
            NSString* node = options[@"node"];
            NSString* profile = options[@"profile"];
            if (![node isKindOfClass:[NSString class]] || !node.isAbsolutePath ||
                ![profile isKindOfClass:[NSString class]] || !profile.length ||
                ![[NSFileManager defaultManager] isExecutableFileAtPath:node]) {
                report("请检查 Node.js 绝对路径和 Chrome 专用档案路径");
                return false;
            }
            Dl_info library;
            if (!dladdr(reinterpret_cast<const void*>(&GetApiVersion), &library)) return false;
            NSString* location = [[NSFileManager defaultManager]
                stringWithFileSystemRepresentation:library.dli_fname length:strlen(library.dli_fname)];
            NSString* directory = location.stringByDeletingLastPathComponent;
            NSString* bridge = [directory stringByAppendingPathComponent:@"chrome-bridge.mjs"];
            auto controller = std::make_unique<Controller>();
            if (!controller->runtime.open(directory)) {
                report("无法解析 MaaFramework 图像和字符串接口");
                return false;
            }
            controller->node = node.fileSystemRepresentation;
            controller->bridge = bridge.fileSystemRepresentation;
            // Resolve from the actual plugin, never the launcher's working directory.
            if (!profile.isAbsolutePath) {
                if (!directory.isAbsolutePath) return false;
                NSMutableDictionary* resolved = [options mutableCopy];
                resolved[@"profile"] = [[directory stringByAppendingPathComponent:profile]
                    stringByStandardizingPath];
                NSData* data = [NSJSONSerialization dataWithJSONObject:resolved options:0 error:nullptr];
                if (!data) return false;
                controller->config.assign(static_cast<const char*>(data.bytes), data.length);
            } else {
                controller->config = config;
            }
            *instance = {&callbacks, sizeof(callbacks), controller.release()};
            return true;
        } catch (...) {
            report("无法创建控制器");
            return false;
        }
    }
}

EXPORT void ReleaseCustomController(void* state) noexcept { delete static_cast<Controller*>(state); }
