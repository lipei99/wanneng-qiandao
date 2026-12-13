# 来源与许可证

本仓库的 `checkins/`、`scripts/`、工具、测试与订阅清单采用 **AGPL-3.0-only**，完整文本见 [LICENSE](LICENSE)。Android 宿主按订阅文件加载 Python；本仓库不包含 Agent2API 的网关、桌面凭据读取、模型转发、Rust 或 WASM 运行时。

- `dailycheckin/` 中保留的七项服务及包初始化来自 Sitoi/dailycheckin，Copyright (c) 2021 Sitoi，保持 MIT 许可，见 [dailycheckin/LICENSE](dailycheckin/LICENSE)。原文件按字节保留；调用范围、TLS 校验和结果确认由 `checkins/daily.py` 适配。
- AI 平台签到 Python 适配依据 ProvidersPlugin/Agent2Providers 的公开源码，包括 ModelScope、WorkBuddy、Loomy、AStudio、LobsterAI、小浣熊。上游 AGPL-3.0 许可保存在 `licenses/Agent2Providers-AGPL-3.0.txt`；相关适配继续使用 AGPL-3.0-only。保留上游作者与贡献者的权利。
- New API 适配依据 qixing-jk/all-api-hub 与 QuantumNous/new-api 的公开接口、状态和回查契约。all-api-hub 的 AGPL-3.0 许可保存在 `licenses/all-api-hub-AGPL-3.0.txt`。本仓库不包含浏览器扩展或后端实现。
- Agent2API、Agent2WebProviders、青龙、QD 和其他候选项目仅作为研究来源；未复制的内容详见 [调研报告](docs/research.md)。

固定的上游提交、文件位置和保留源码 SHA-256 见 [sources.lock.json](sources.lock.json)。分发时应保留本文件、许可证及对应源码；APK 内置包包含脚本源码与许可证，完整开发源码通过本公开仓库提供。平台名称与商标归各自所有者。
