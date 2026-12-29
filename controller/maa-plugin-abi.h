#pragma once

#include <stdint.h>

// MaaFramework v6.1.0-beta.1, MaaCustomController.h and MaaCustomControllerPlugin.h.
extern "C" {
typedef uint8_t MaaBool;
typedef uint64_t MaaSize;
typedef struct MaaStringBuffer MaaStringBuffer;
typedef struct MaaImageBuffer MaaImageBuffer;

struct MaaCustomControllerCallbacks {
    MaaBool (*connect)(void*);
    MaaBool (*connected)(void*);
    MaaBool (*request_uuid)(void*, MaaStringBuffer*);
    uint64_t (*get_features)(void*);
    MaaBool (*start_app)(const char*, void*);
    MaaBool (*stop_app)(const char*, void*);
    MaaBool (*screencap)(void*, MaaImageBuffer*);
    MaaBool (*click)(int32_t, int32_t, void*);
    MaaBool (*swipe)(int32_t, int32_t, int32_t, int32_t, int32_t, void*);
    MaaBool (*touch_down)(int32_t, int32_t, int32_t, int32_t, void*);
    MaaBool (*touch_move)(int32_t, int32_t, int32_t, int32_t, void*);
    MaaBool (*touch_up)(int32_t, void*);
    MaaBool (*click_key)(int32_t, void*);
    MaaBool (*input_text)(const char*, void*);
    MaaBool (*key_down)(int32_t, void*);
    MaaBool (*key_up)(int32_t, void*);
    MaaBool (*scroll)(int32_t, int32_t, void*);
    MaaBool (*relative_move)(int32_t, int32_t, void*);
    MaaBool (*shell)(const char*, int64_t, void*, MaaStringBuffer*);
    MaaBool (*inactive)(void*);
    MaaBool (*get_info)(void*, MaaStringBuffer*);
};

struct MaaCustomControllerPluginInstance {
    const MaaCustomControllerCallbacks* callbacks;
    MaaSize callbacks_size;
    void* controller_arg;
};
}
