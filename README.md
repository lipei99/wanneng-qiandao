# 万能签到订阅库

供 OneCheckin Android 使用的公开签到库，当前整理 **18 项**独立入口。凭据保存在手机本机加密存储，GitHub 仓库只提供脚本、表单与来源记录。

在 OneCheckin「订阅源」中添加：

```text
https://github.com/lipei99/wanneng-qiandao
分支：main
```

App 读取根目录 [onecheckin.json](onecheckin.json)，下载并校验成功后切换版本；同步本身不执行脚本。新版 App 内置这份精选目录，可离线浏览；点击更新即可同步本仓库。旧版 App 也可通过添加仓库地址订阅。

## 已整理的入口

| 类别 | 服务 |
| --- | --- |
| AI 平台 | WorkBuddy 国内版、ModelScope 国内站 / 国际站、Loomy、讯飞 AStudio、有道龙虾 LobsterAI、小浣熊 |
| 通用站点 | 启用了签到功能的 New API 兼容站点 |
| 社区 | 百度贴吧、恩山无线论坛、飞牛社区、V2EX、什么值得买 |
| 云盘与工具 | 百度网盘、阿里云盘、有道云笔记 |
| 视频 | 哔哩哔哩直播、哔哩哔哩漫画 |

这些入口已完成源码核对和离线响应测试，**未使用真实账号验证**。平台可能调整接口、奖励与风控规则；“已适配”不代表承诺当前账号一定能签到。具体字段、登录方式和限制见清单描述及 [调研报告](docs/research.md)。

本次 Python 3.11 / requests 2.32.3 环境下 33 项离线测试通过，见 [验证记录](docs/validation.json)。

## 配置和执行

1. 在「可订阅」中选择服务，网页登录或填写本机签到凭据。
2. 设置每日时间，先手动执行一次核对结果，再保留定时计划。
3. 凭据失效时重新登录；需要短信、验证码、扫码确认时，在官方网页手动完成。

ModelScope 的国内 / 国际登录态分开，支持 `ms-` 令牌或 `m_session_id` Cookie。WorkBuddy 使用国内版官方会话，不会消耗或轮换 refreshToken。Loomy 使用现有 session；AStudio 使用包含 `token` 和 `account_id` 的网页 Cookie。有道龙虾与小浣熊使用现有访问令牌，过期需重新填写。

New API 需要自己的 HTTPS 站点、用户 ID 和账号 Cookie / 账号令牌，模型调用用的 API Key 不能替代网页登录。不同站点的验证码要求不同；不自动绕过验证，不轮询重放领取。

仅安排日常签到：哔哩哔哩拆分直播与漫画，不运行观看、分享或投币任务；百度网盘不代答题；有道云笔记不运行广告任务；什么值得买不调用抽奖入口。阿里云盘仅使用 access_token 并核对签到记录，不自动刷新或领奖。

## 本地维护

Python 3.11，仅需宿主预置的 `requests`。本库不自动安装 pip / npm 依赖，不调用脚本的全局更新或通知入口。

```bash
python tools/build_catalog.py --check
python -m unittest discover -s tests -v
```

修改服务时同步更新 `tools/build_catalog.py`，再运行 `python tools/build_catalog.py` 生成清单与固定入口。上游源码固定版本、文件哈希与适配依据见 [sources.lock.json](sources.lock.json)。CI 只运行离线检查，不要求任何签到账号。

本库适配代码采用 AGPL-3.0-only，保留的 dailycheckin 原源码采用 MIT；见 [NOTICE.md](NOTICE.md)。订阅代码在 App 进程内运行，请只订阅你信任的来源。
