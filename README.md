# MaaEnd-MacChrome

**v0.1.0-alpha · Apple Silicon · 简体中文 · 非官方源码预发布**

> [!WARNING]
> [《明日方舟：终末地》公平运营声明](https://endfield.hypergryph.com/news/5907)禁止在游戏中使用第三方工具，违规可能导致收益被扣除、账号冻结或封停。本项目没有获得游戏官方授权。请遵守服务规则。工程验证可使用[离线测试页](docs/development.md)，无需游戏账号。

让 [MaaEnd](https://github.com/MaaEnd/MaaEnd) 在 macOS 上通过专用 Chrome 窗口获取云游戏画面，并将任务动作映射为鼠标和键盘输入。无需安卓模拟器。此仓库提供适配代码，在本机从指定版本的 MaaEnd 生成独立应用。源码包不含游戏文件、登录数据、MaaEnd 安装包或预编译控制器。

[下载预发布源码](https://github.com/LovelyShark35/MaaEnd-MacChrome/releases/tag/v0.1.0-alpha) · [安装与故障排查](docs/setup.md) · [开发与离线验证](docs/development.md) · [反馈问题](https://github.com/LovelyShark35/MaaEnd-MacChrome/issues/new/choose)

## 适用环境

| 组件 | 首版范围 |
| --- | --- |
| 设备 | Apple Silicon Mac，原生 arm64 环境。编译目标为 macOS 13 及以上，其他系统和机型尚未全面验证 |
| 上游 | 只接受 [MaaEnd v3.5.0-beta.5](https://github.com/MaaEnd/MaaEnd/releases/tag/v3.5.0-beta.5) 的 macos-aarch64 版本 |
| 依赖 | Google Chrome、Node.js 22.4+（需内置 WebSocket）、Python 3.9+、Xcode Command Line Tools |
| 界面 | 简体中文，默认窗口，Chrome 缩放 100% |

## 本地构建

下载并解压源码，进入源码目录。可双击「环境诊断.command」和「安装.command」，或在终端运行以下命令。

```sh
zsh 环境诊断.command
zsh 安装.command
```

安装脚本编译控制器，复制本机 MaaEnd 并在副本中写入适配资源，生成本地签名的 `MaaEnd Chrome Alpha.app`。已有同名应用时会停止。安装不会自动开始任务。

## 目前支持到哪一步

以下记录来自开发版在单台 Mac 上的使用和离线回放。**公开 Alpha 尚未完成跨设备和整轮实机验收。**

| 任务 | 已实现的行为 | 已知限制 |
| --- | --- | --- |
| 日常、邮件、通行证 | 可先做指定日常，再领奖 | 依赖当天任务和材料，部分动作会消耗资源 |
| 帝江号 | 收取、会客室、制造舱和培养舱 | 满库分支经过离线回放，仍需核对实际赠予、交流和培养 |
| 据点交易 | 沿用已选货品，核对最大份数后提交 | 会消耗库存，无法确认最大值时停止 |
| 信用点购物 | 优先商品、折扣队列、可选刷新与补购 | 会消费游戏内信用点，见下方配置 |
| 重建禁区 | 武陵维护奖励 | 仅支持维护奖励 |
| 资源回收站、环境监测 | 回收、武陵终端检查 | 地图退出和自动移动仍属实验功能 |
| 自动囤货 | 沿用上游选品策略，支持两地 | 会花费地区调度券，市场定位仍可能失败 |
| 好友访问 | 接入上游入口 | 完整流程待验证 |

没有提供自动排队登录、生态农场或地图材料自动采集。出现画面错位或意外消费提示时应立即停止。任务窗口显示完成不代表每个子步骤都成功。

## 信用点规则

信用点任务会尝试购买嵌晶玉和武库配额，即使余额低于补购门槛。其余折扣商品均参与排序，常规补购仅限在界面选择的商品。**未勾选常规商品也可能发生购买。**

构建前可以编辑 [credit.json](credit.json)。修改后需重新构建。

| 配置 | 默认值 | 含义 |
| --- | --- | --- |
| `stop_below` | 300 | 余额低于该值时停止折扣和常规补购，不保证留下此余额 |
| `allow_refresh` | false | 关闭消耗 80 信用点的刷新 |
| `refresh_above` | 500 | 开启刷新后，折扣清空且余额严格大于该值才允许刷新，每轮至多一次 |

## 隐私与许可证

浏览器调试接口仅绑定本机回环地址。专用档案含登录状态，只用于此项目，不要公开。上游应用可能共用 MXU 日志目录。请勿上传原始日志、截图、浏览器档案或本地构建产物。项目不提供任何账号安全保证。

基于 [AGPL-3.0](LICENSE) 发布，依赖与修改范围见 [NOTICE](NOTICE.md)。与 MaaEnd、MaaFramework、鹰角网络和 Google 均无官方隶属关系。
