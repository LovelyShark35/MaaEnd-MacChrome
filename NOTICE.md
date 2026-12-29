# 许可与来源

MaaEnd-MacChrome v0.1.0-alpha 是独立维护的非官方适配项目。项目新增代码按 [GNU AGPL 第 3 版](LICENSE) 发布。第三方材料保留各自的许可与署名。

| 来源 | 用途 | 许可 |
| --- | --- | --- |
| [MaaEnd v3.5.0-beta.5](https://github.com/MaaEnd/MaaEnd/tree/v3.5.0-beta.5) 及其贡献者 | 使用任务名称、节点定义、资源结构与流程。安装时在用户机器上生成修改后的应用副本 | [AGPL-3.0](https://github.com/MaaEnd/MaaEnd/blob/v3.5.0-beta.5/LICENSE) |
| [MaaFramework v6.1.0-beta.1](https://github.com/MaaXYZ/MaaFramework/tree/v6.1.0-beta.1) 及其贡献者 | 控制器接口与动态调用。项目的 `controller/maa-plugin-abi.h` 是为该版本整理的精简声明，源自 MaaCustomController.h 和 MaaCustomControllerPlugin.h | [LGPL-3.0](LICENSE.MaaFramework.md)，另见 [GNU GPL 第 3 版](https://www.gnu.org/licenses/gpl-3.0.html) |

## 本版改动

2026-12-29 首次公开适配源码。增加 macOS 自定义控制器、Chrome 桥接程序和本地构建脚本。安装器在副本内调整控制器、资源清单、任务入口、选项及应用标识，添加云端界面适配节点和本地 Python 任务代理。原始 MaaEnd.app 保持不变。

发行包未捆绑 MaaEnd、MaaFramework 动态库、游戏素材、浏览器或用户档案。运行时所需的第三方软件由使用者另行取得。项目名称中提及的产品及商标归各自权利人所有。
