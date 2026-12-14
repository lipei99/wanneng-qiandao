# 来源与许可证

本仓库的 `checkins/`、`scripts/`、工具、测试与订阅清单采用 **AGPL-3.0-only**，完整文本见 [LICENSE](LICENSE)。Android 宿主按订阅文件加载 Python；本仓库不包含 Agent2API 的网关、桌面凭据读取、模型转发、Rust 或 WASM 运行时。

- `dailycheckin/` 中保留的七项服务及包初始化来自 Sitoi/dailycheckin，Copyright (c) 2021 Sitoi，保持 MIT 许可，见 [dailycheckin/LICENSE](dailycheckin/LICENSE)。原文件按字节保留；调用范围、TLS 校验和结果确认由 `checkins/daily.py` 适配。
- AI 平台签到 Python 适配依据 ProvidersPlugin/Agent2Providers 的公开源码，包括 ModelScope、WorkBuddy、Loomy、AStudio、LobsterAI、小浣熊。上游 AGPL-3.0 许可保存在 `licenses/Agent2Providers-AGPL-3.0.txt`；相关适配继续使用 AGPL-3.0-only。保留上游作者与贡献者的权利。
- New API 适配依据 qixing-jk/all-api-hub 与 QuantumNous/new-api 的公开接口、状态和回查契约。all-api-hub 的 AGPL-3.0 许可保存在 `licenses/all-api-hub-AGPL-3.0.txt`。本仓库不包含浏览器扩展或后端实现。
- 米游社国服与 HoYoLAB 国际服签到适配依据 Marchen-orz/MiyoQian（MIT）的公开源码与接口整理，只保留"游戏社区签到"，不含米游币任务、云游戏签到、商品兑换、设备指纹申请与打码。上游为 MIT 许可，相关适配继续使用 AGPL-3.0-only 并保留上游作者权利。
- GLaDOS、WPS、海底捞、天翼云盘、CSDN、掘金签到适配参考 OreosLab/checkinpanel（MIT）的单文件脚本，去掉了青龙面板的环境变量读取与通知发送，只保留签到与结果核对。
- 夸克网盘与 NodeSeek 签到适配参考 agluo/ql-script-hub（MIT）；ikuuu 机场签到参考 bighammer-link/jichang_dailycheckin（MIT）。同样只保留签到，去掉随机延迟、收益统计与通知。
- 中国移动云盘（139 云盘）签到链路参考 deeplee/personal-scripts（MIT，139_yunduo.py）：Basic token 换 SSO 再换 JWT 后调用 H5 云朵中心；只做签到，不做上传任务、互动礼与奖品兑换。UC 网盘与夸克同属阿里系，接口结构一致。
- 网易云音乐、腾讯视频、爱奇艺签到适配同样参考 deeplee/personal-scripts（MIT）；只保留签到，去掉抽奖、多账号轮询与通知。网易云 weapi 的 AES-128-CBC + RSA 加密在本地用 pycryptodome 完成。
- Agent2API、Agent2WebProviders、青龙、QD 和其他候选项目仅作为研究来源；未复制的内容详见 [调研报告](docs/research.md)。

固定的上游提交、文件位置和保留源码 SHA-256 见 [sources.lock.json](sources.lock.json)。分发时应保留本文件、许可证及对应源码；APK 内置包包含脚本源码与许可证，完整开发源码通过本公开仓库提供。平台名称与商标归各自所有者。
