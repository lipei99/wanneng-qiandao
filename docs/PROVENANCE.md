# 来源谱系与维护规则

这篇文章回答三个问题：**入口从哪里来**、**上游更新时怎么跟进**、**别人如何提交新入口**。

> 读者：OneCheckin 使用者、精选订阅库维护者、想贡献签到入口的人。
> 相关文件：`sources.lock.json`（机器可核对的来源记录）、`NOTICE.md`（许可证声明）、`CONTRIBUTING.md`（提交流程）、`docs/research.md`（选题依据）。

---

## 1. 来源谱系

精选库目前 35 项入口，按来源分成六组。所有 Python 适配代码统一采用 AGPL-3.0-only；引用的上游源码保留各自许可证。

| 来源 | 许可证 | 入口数 | 接入内容 | 上游仓库 |
| --- | --- | --- | --- | --- |
| Sitoi/dailycheckin | MIT | 11 | 贴吧、百度网盘、恩山、飞牛、V2EX、什么值得买、有道云笔记、阿里云盘、B 站直播 / 漫画 / 每日登录奖励 | [Sitoi/dailycheckin](https://github.com/Sitoi/dailycheckin) |
| ProvidersPlugin / 社区 | AGPL-3.0 / MIT | 7 | WorkBuddy、ModelScope 国内 / 国际、Loomy、AStudio、LobsterAI、小浣熊、New API 通用站点 | 见 `sources.lock.json` |
| Agent2Providers 生态 | MIT / AGPL-3.0 | 2 | 米游社国服游戏签到、HoYoLAB 国际服签到 | [Marchen-orz/MiyoQian](https://github.com/Marchen-orz/MiyoQian) |
| OreosLab/checkinpanel | MIT | 6 | GLaDOS、WPS、海底捞、天翼云盘、CSDN、掘金 | [OreosLab/checkinpanel](https://github.com/OreosLab/checkinpanel) |
| agluo/ql-script-hub | MIT | 2 | 夸克网盘、NodeSeek | [agluo/ql-script-hub](https://github.com/agluo/ql-script-hub) |
| deeplee/personal-scripts | MIT | 4 | 中国移动云盘、网易云音乐、腾讯视频、爱奇艺 | [deeplee/personal-scripts](https://github.com/deeplee/personal-scripts) |
| 其他 | MIT | 3 | ikuuu 机场（jichang_dailycheckin）、UC 网盘（阿里系接口） | 见 `sources.lock.json` |

### 关键原则

1. **只做签到**：不抽奖、不抢购、不商品兑换、不做社交任务。
2. **不自动打码**：遇到人机验证只报告失败并提示手动处理。
3. **明确业务成功**：HTTP 2xx、脚本跑完、动作点击成功都不算成功。
4. **不含用户凭据**：仓库里只有脚本与声明，Cookie/Token 留在用户手机加密存储。

---

## 2. 上游更新时怎么跟进

你提到“实际用这么多签到，只能采用原项目更新即更新的方式”。这是对的：**优先跟进上游，而不是自己重写。**

### 2.1 日常维护流程

```
上游有更新
   ↓
核对变更：是接口地址、签名、字段名，还是新增平台？
   ↓
只改对应 checkins/*.py 的适配层，不动用户任务配置
   ↓
更新 sources.lock.json 的上游提交哈希
   ↓
python tools/build_catalog.py --check
python -m unittest discover -s tests
   ↓
提交、推送、发版
```

### 2.2 三种变更的处理

| 上游变更 | 处理方式 |
| --- | --- |
| 接口域名 / 路径调整 | 改适配层常量，保留旧实现作为回退，测试里加新响应样本 |
| 签名算法变化 | 隔离到独立函数（如 `crypto.ds`、`weapi_encrypt`），单独写断言测试 |
| 新增签到服务 | 先评估是否符合“只做签到、不自动打码”；通过后才加入清单 |
| 上游停更 / 归档 | 在 `sources.lock.json` 标记 `archived`，不再跟进，必要时本地维护 |

### 2.3 App 端如何拿到更新

有两条路径，互不依赖：

1. **在线同步**：App 从 `lipei99/wanneng-qiandao` 下载 ZIP，校验后切换版本。用户点「更新」或每 12 小时自动检查。
2. **内置回退**：新版本 App 自带精选包。若在线仓库还没同步到最新，App 会把内置包里在线缺失的入口补进清单，脚本执行时也能回退到内置目录。

因此即使你暂时不更新仓库，升级 App 也能拿到新入口；但**长期应保持一致**，以在线仓库为准。

### 2.4 版本发布检查

- `gradle/libs.versions.toml` 的 `appVersion` / `appVersionCode` 递增；
- `SubscriptionManager.BUNDLED_REVISION` 递增（内置 ZIP 内容变化时必须改）；
- `build.ps1 -Tests` 与 Python 测试通过；
- 真机覆盖安装，确认旧任务、日志、订阅、凭据不丢。

---

## 3. 别人如何提交新入口

这一节写给贡献者。App 里「设置 → 提交签到入口」会导出贡献包，但也可以手工准备。

### 3.1 提交前必须满足

一个入口要被接受，必须同时满足：

- [ ] 只做签到；不含抽奖、抢购、商品兑换、社交任务；
- [ ] 不自动处理滑块、短信、扫码、人机验证；
- [ ] 用明确业务信号判断成功（返回码、奖励到账、状态回查），不能用 HTTP 200 或“脚本没报错”代替；
- [ ] 凭据从本机加密存储读取，脚本与仓库里不写真实 Cookie/Token；
- [ ] 上游许可证明确，允许被引用；
- [ ] 有离线测试（合成响应），不依赖真实账号；
- [ ] 标注是否用真实账号验证过。

### 3.2 用 App 导出贡献包

1. 在 App 里先把入口调通（可以用「抓包创建任务」快速生成 HTTP 配置）；
2. 进入「设置 → 提交签到入口」；
3. 选择入口，填写署名、上游仓库、许可证、备注；
4. 勾选是否真实账号验证；
5. 导出 ZIP，提交到仓库 Issue 或 PR。

包内固定包含：

| 文件 | 说明 |
| --- | --- |
| `contribution.json` | 入口声明、字段、来源、验证状态、目标路径 |
| `scripts/<id>.py` | 脚本原文（脚本类入口才有） |
| `NOTICE.md` | 来源与许可证声明 |
| `README.md` | 使用说明 |

**包里绝不会有真实凭据、日志或本机数据。**

### 3.3 手工提交

如果不用 App 导出：

1. Fork 仓库，新建分支；
2. 在 `checkins/` 添加适配模块，在 `scripts/` 添加薄入口（可由 `tools/build_catalog.py` 生成）；
3. 在 `NOTICE.md`、`sources.lock.json` 登记来源与许可证；
4. 在 `tests/test_checkins.py` 添加离线测试；
5. 运行 `python tools/build_catalog.py --check` 与全部测试；
6. 开 PR，说明来源、验证范围、已知限制。

### 3.4 维护者合并流程

```
收到 Issue / PR
   ↓
检查：是否只签到？是否自动打码？是否有明确成功信号？是否含凭据？
   ↓
检查许可证与 sources.lock.json
   ↓
跑 build_catalog.py --check + 全部离线测试
   ↓
合并 → 递增内置版本 → 构建 APK → 真机验证
```

详细提交规范见 [CONTRIBUTING.md](../CONTRIBUTING.md)。

---

## 4. 验证边界

所有离线测试只能证明：脚本能加载、响应能被正确解析、失败不会被误报成功。

**不能证明**：真实账号能登录、能通过验证码、能领到奖励。

因此：

- 贡献者如用真实账号验证，请在包里标注；
- 维护者合并后应在体验说明里写清验证范围；
- 用户第一次使用新入口时，先手动执行一次核对业务结果。
