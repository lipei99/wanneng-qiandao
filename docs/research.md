# GitHub 签到项目调研与接入结论

核对日期：2026-12-13。通过 GitHub 仓库检索、项目文档和固定提交源码交叉核对；不依据 Star 数推断可用性。通用搜索接口当次不可用，GitHub 站内检索亦有频率限制，因此本表是已核对项目的整理，不代表穷尽 GitHub。

## 项目比较

| 项目 | 能提供的内容 | 本次处理 | 限制与来源 |
| --- | --- | --- | --- |
| [Agent2API](https://github.com/aimod-cc/Agent2API) | 网关、插件发现、登录、签到与报表 | 保留 App 现有 OpenAI 兼容网关能力；从提供商仓库抽取独立签到契约 | Rust / 桌面 / WASM 组件不能直接放进 Rhino 或 Python，AGPL-3.0 |
| [Agent2Providers](https://github.com/ProvidersPlugin/Agent2Providers) | 多家 AI 平台的业务签到与奖励核对 | 适配 ModelScope 两地区、WorkBuddy 国内版、Loomy、AStudio、LobsterAI、小浣熊，共 7 入口 | Python 适配不含模型代理、桌面文件读取、refreshToken 换发；按 AGPL-3.0 分发 |
| [Agent2WebProviders](https://github.com/ProvidersPlugin/Agent2WebProviders) | 清言与 Tabbit 签到 | 本次只记录接口与阻碍 | 清言需要签名密钥与持久设备号；Tabbit 需要分地区签名/登录协议；不能只 POST 后宣称兼容 |
| [dailycheckin](https://github.com/Sitoi/dailycheckin) | 社区、工具、云盘签到 | 保留 7 项 MIT 原源码，包一层适配；另写 B 站两个独立入口和阿里云盘，共 10 入口 | 原始混合任务需要限制调用范围；部分接口年代久远；未验证真实账号 |
| [All API Hub](https://github.com/qixing-jk/all-api-hub) | New API 与多种站点的签到适配、状态确认 | 适配 New API 通用入口，并采用签到前后状态回查 | 不能由此宣称全量兼容所有 API 站，AGPL-3.0 |
| [New API](https://github.com/QuantumNous/new-api/blob/2d8e50bf36e94200b809dfb39e73624ec48b1e23/controller/checkin.go) | 原生 `/api/user/checkin` GET/POST 协议 | 核对 success、enabled、checked_in_today 的实际字段 | 管理员须开启签到；API Key 与账号令牌不同 |
| [青龙](https://github.com/whyour/qinglong) | 脚本订阅、定时、环境变量、通知 | 复用本 App 已有的相同管理能力，纳入后续功能参考 | 不把 Node.js / Bash / Docker 任务直接列为手机可运行脚本 |
| [QD](https://github.com/qd-today/qd) / [公共模板](https://github.com/qd-today/templates) | HTTP 多步请求、HAR 模板、模板版本 | 记录为后续 HAR 导入设计来源 | 当前 App 没有 HAR 解释器；模板各自条款需逐项核对，不能整库搬运 |
| [binux/qiandao](https://github.com/binux/qiandao) | 早期请求模板框架 | 对照 QD 演进，仅作参考 | 项目年代较早，不作为新依赖 |
| [checkinpanel](https://github.com/OreosLab/checkinpanel) | 大量面板脚本和配置 | 仅列候选服务，不复制 | README 存在额外分发限制，运行时含 Node / Bash / Java 等，不适合直接打包 |
| [workbuddy-manager](https://github.com/ithtelab/workbuddy-manager) | 账号池、签到、保活 | GitHub 搜索发现，待独立许可证与接口审查 | 本次未完成源码核对，不标记为已接入 |

## 已实现入口的验收口径

| 服务 | 本机签到凭据 | 确认成功的证据 | 当前边界 |
| --- | --- | --- | --- |
| ModelScope 国内 / 国际 | `ms-` 令牌或网页登录 Cookie | 北京当日 EARN / daily_active / 正 total_amount 流水 | 分地区、分页最多 10 页；不把登录请求或其它发放视为签到 |
| WorkBuddy 国内 | accessToken、uid，可选企业与 domain | 明确完成标记或正奖励；明确重复签到单独标为已完成 | 不接国际版活跃上报，不刷新令牌 |
| Loomy | 登录 session | `code == "000000"` 的幂等每日刷新回执 | 不虚构到账数额，不导入电脑文件 |
| AStudio | Cookie 中的 token / account_id | 每日活动明确启用、初始化正常、通用或星火积分增加 | 零变化显示待确认，不推断已领 |
| LobsterAI | accessToken、客户端版本 | 活动有效、当日明确未签、允许 check_in、领取后回查 claimedToday | 同账号/活动/北京日期固定 UUID 幂等键，单次提交 |
| 小浣熊 | token、可选组织码 | 北京当日 daily_grant 正积分流水 | 只触发每日发放，不领取一次性福利 |
| New API 通用 | HTTPS 站点、用户 ID、Cookie 或账号令牌 | GET 状态允许签到，POST 接受，GET 回查今日完成 | 不提供验证码自动化；One API、AnyRouter、SSPanel 等不能自动视为兼容 |
| 贴吧 / 论坛 / 什么值得买 | 网页 Cookie | 上游明确签到结果；贴吧至少一吧完成且失败数为 0 | 强制 TLS 校验；HTTP 旧地址升级 HTTPS，无法访问则失败 |
| 百度网盘 | Cookie | 签到返回正成长值 | 不代答每日题；0 或字段缺失不报成功 |
| 有道云笔记 | Cookie | 签到返回正空间奖励 | 不做广告/同步奖励；0 显示未确认 |
| B 站直播 / 漫画 | Cookie | 原生成功码或明确重复签到码 | 不投币、不分享、不上报视频观看 |
| 阿里云盘 | access_token | success=true，signInCount 合法，匹配 day 的 normal 记录 | 不刷新令牌、不自动领奖；仍需真实账号核对字段 |

18 项入口均附带表单，可由 Python 3.11 + requests 运行。测试使用合成响应，测试通过只能证明适配逻辑与宿主加载兼容，不能证明平台接受真实账号。

## 后续适配顺序

1. **清言、Tabbit**：先明确合法可配置签名资料与持久设备身份的输入方式，再接每日积分；不把缺签名的半成品放进可添加列表。
2. **AutoClaw、Qoder、Trae、CodeArts、豆包工作、OfficeAce、QuWork**：逐家检查设备绑定、原始设备标识、签名、套餐状态与不确定领取后的持久记录。某些上游自己的实现也注明“未用真实账号验证”；不得将它们标为已验证。
3. **天翼云盘、掘金、GLaDOS、HiFiNi 等**：从可再分发的原始仓库逐项核对，补充登录字段、业务回执与离线测试。
4. **HAR 模板与 Node.js 生态**：分别增加受控多步请求解释器或 Node 运行时后再讨论导入，现有 Rhino 只支持 Auto.js 常用子集。

已知无签到的 Kiro、Antigravity、QwenWork 不建立假的签到入口。原 dailycheckin 的小米运动、i 茅台、百度站点提交，以及混合社交/广告/抽奖任务不在新精选中；App 的旧订阅和既有任务保留。

## 更新与验证

脚本来自固定提交，见 [sources.lock.json](../sources.lock.json)。更新上游前核对差异、许可证、依赖和调用范围；不能自动下载后直接运行。每项适配至少验证成功、重复、鉴权失败、空响应、不确定回执；需要回查的平台还要验证“请求成功但回查未完成”。

整个仓库只包含公开代码和合成测试数据。登录态、用户信息、私钥、令牌不进入仓库。CI 不接触真实平台账号。
