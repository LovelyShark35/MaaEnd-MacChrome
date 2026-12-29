# 开发与离线验证

## 项目结构

| 文件 | 职责 |
| --- | --- |
| `install.py` | 核对上游版本、生成任务资源、装配与签名 |
| `controller/chrome-controller.mm` | 实现 MaaFramework 自定义控制器，管理本机 Node 子进程 |
| `controller/chrome-bridge.mjs` | 校验目标页、读取画面并换算输入坐标 |
| `task_overrides.py` | 为本机上游资源生成流程覆盖，保留用户任务选项 |
| `mac_chrome_tasks.py` | 自定义交易数量识别、信用点购物及扣款校验 |
| `tests/controller_smoke.py` | 临时本机网页与独立浏览器档案，检查输入和截图 |

## 离线复现

准备[构建依赖](setup.md)和指定版本的 MaaEnd，无需登录游戏。在源码根目录运行以下命令。

```sh
zsh 环境诊断.command
sh controller/build.sh
python3 -B tests/controller_smoke.py
python3 -B tests/controller_smoke.py --width 1165 --height 740
```

测试程序只在回环地址启动临时 HTTP 服务，并在新的无头 Chrome 进程中打开测试页。它依次检查 1280×720 输出、点击、拖动、按键和相对移动，然后关闭该进程。测试使用默认应用安装路径。自定义路径可通过 `--chrome` 指定 Chrome 可执行文件，`--framework` 指定上游应用内的 libMaaFramework.dylib，`--node` 指定 Node 可执行文件。

控制器冒烟测试不覆盖 OCR、任务跳转和游戏内结算。发布包不含私人截图。报告识别问题时，请提供界面文字、按钮状态和复现步骤。不要附含个人信息的素材。

## 下一步

- 分开记录会客室、制造舱和培养舱结果，确认返回控制中枢后再继续。
- 补充可公开的合成样本，覆盖满库、无库存、折扣标识不清和窗口变形。
- 收集不同 Apple Silicon 机型与缩放设置下的离线数据。分别记录构建、控制器、识别和完整任务的验证状态。
