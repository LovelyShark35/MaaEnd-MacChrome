# 安装与故障排查

先阅读[风险提示](../README.md)。上游软件、网络服务与本地编译工具需自行安装。不要把账号、验证码或浏览器档案交给他人。

## 准备

1. 从 [MaaEnd 指定版本](https://github.com/MaaEnd/MaaEnd/releases/tag/v3.5.0-beta.5) 获取 `MaaEnd-macos-aarch64-v3.5.0-beta.5.dmg`，将上游应用放入「应用程序」。保留未改动的原件。
2. 安装 [Chrome](https://www.google.com/chrome/)、[Node.js](https://nodejs.org/) 和 [Python 3](https://www.python.org/downloads/macos/)。可在终端运行 `xcode-select --install` 安装命令行开发工具。
3. 解压本项目，进入含有 `install.py` 的目录。在终端依次运行 `zsh 环境诊断.command`、`zsh 安装.command`。检查来源和代码后再运行。请勿关闭系统安全保护。
4. 安装器会读取「应用程序」或当前用户的 Applications 文件夹。自定义位置可以在同一终端会话设置以下变量，然后运行脚本。

```sh
export MAAEND_APP="/Volumes/Apps/MaaEnd.app"
export CHROME_APP="/Volumes/Apps/Google Chrome.app"
zsh 环境诊断.command
zsh 安装.command
```

## 本地组件

- 「打开云终末地.command」为官方网页创建独立 Chrome 档案和本机随机调试端口。自定义 Chrome 路径时在已设置变量的终端中运行脚本。不要将该端口转发到网络。
- 「启动助手.command」仅启动同目录内的 Alpha 应用。控制器名称为「Mac Chrome 云终末地」。请遵守[官方运营声明](https://endfield.hypergryph.com/news/5907)。调试控制器本身请用[本地测试](development.md)。
- 独立档案路径是 `~/Library/Application Support/MaaEnd-MacChrome-Alpha/chrome-profile`。安装器记录本机 Node、Python 和档案路径，跨设备请重新构建。适配版与其他 MaaEnd 可能共用 MXU 的部分配置或日志，避免同时运行。
- 不会自动接管普通浏览器。保持单个专用窗口、默认尺寸和 100% 缩放。窗口太窄时控制器会尝试恢复尺寸。不要在运行中切换屏幕、最小化、切换全屏或手动干预。

## 常见故障

| 现象 | 检查方式 |
| --- | --- |
| 未检测到 MaaEnd 或版本不符 | 确认选择的是未修改的指定版本，检查应用名和安装路径 |
| 找不到 Node 或 Python | 检查终端的 `node --version` 和 `python3 --version`。版本管理器用户可在已激活的终端直接执行 `python3 -B install.py` |
| 找不到编译器 | 完成 Command Line Tools 安装，确认 `xcrun --find clang++` 成功 |
| 连接失败 | 诊断中的端口文件可能已过期。检查是否有多个同名页面、浏览器缩放或窗口尺寸变化。不要反复点击任务启动 |
| 领取或购买超时 | 先停止并核对库存、余额与界面，避免重复提交。记录任务名、最后一步及时间，无需上传原始日志 |

## 更新和卸载

退出应用和专用窗口。更新时将新源码解压到空目录并重新构建，保留旧目录即可回退。卸载时将本项目目录及生成的 Alpha 应用移入废纸篓即可。浏览器档案会保留。如需清除登录状态，请先确认档案目录，再手动移除上述 Alpha 专用档案。不要删除其他 Chrome 档案或 MXU 公共目录。
