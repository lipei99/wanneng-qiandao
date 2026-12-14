# 贡献指南

欢迎提交新的签到入口，也欢迎修复失效接口。这个仓库只做一件事：**为 OneCheckin 提供可信、可维护的签到脚本与配置声明。**

## 先读这些

- [来源谱系与维护规则](docs/PROVENANCE.md)：入口从哪里来、上游怎么跟进、贡献包怎么处理；
- [调研报告](docs/research.md)：已评估过哪些平台、哪些不适合接入；
- `sources.lock.json`：上游提交与许可证记录；
- `NOTICE.md`：许可证声明。

## 什么会被接受

### 必须满足

- [ ] **只做签到**：不抽奖、不抢购、不商品兑换、不做社交互动任务；
- [ ] **不自动打码**：遇到滑块、短信、扫码、人机验证，只报告失败并提示手动处理；
- [ ] **明确业务成功信号**：返回码、奖励到账、状态回查；不能用 HTTP 200、脚本没报错代替成功；
- [ ] **凭据不落仓库**：Cookie/Token 从环境变量读取，测试用假值，不写真实账号；
- [ ] **许可证清楚**：允许引用，且已在 `sources.lock.json` 登记；
- [ ] **有离线测试**：合成响应覆盖成功 / 已签到 / 失败 / 登录过期；
- [ ] **单一职责**：一个入口只签一个服务，不打包全家桶。

### 明确不接受

- 自动处理验证码、短信、扫码；
- 抢购、秒杀、商品兑换、领券套利；
- 无许可证或来源不明的代码；
- 把真实 Cookie、Token、账号密码写进仓库；
- 只能靠真实账号才能验证、无法写离线测试的脚本。

## 两种提交方式

### 方式一：用 App 导出贡献包（推荐给普通用户）

OneCheckin →「设置 → 提交签到入口」，导出 ZIP，然后在仓库开 Issue：

```text
标题：[新入口] 服务名
正文：粘贴 contribution.json 的内容，附上 ZIP（如需）
```

贡献包只包含脚本、入口声明、来源与许可证说明，**不含任何本机凭据或日志**。

### 方式二：Pull Request（推荐给开发者）

```bash
git clone https://github.com/lipei99/wanneng-qiandao.git
cd wanneng-qiandao
git checkout -b add-xxx
```

1. 在 `checkins/` 添加适配模块，在 `scripts/` 添加薄入口；
2. 修改 `tools/build_catalog.py` 的 `catalog()`，用 `add(...)` 注册入口；
3. 生成清单与脚本：

```bash
python tools/build_catalog.py
python tools/build_catalog.py --check
```

4. 在 `NOTICE.md` 写明来源与许可证，`sources.lock.json` 登记上游提交哈希；
5. 在 `tests/test_checkins.py` 添加离线测试；
6. 运行全部测试：

```bash
python -m unittest discover -s tests -v
```

7. 提交 PR，说明：

- 平台名称与接口来源；
- 成功判定依据；
- 是否用真实账号验证；
- 已知限制。

## 代码约定

### 目录结构

```
checkins/       适配层：每个平台一个模块或函数，返回 dict
scripts/        由 build_catalog.py 生成的薄入口，result = run(lambda: ...)
tools/          清单生成与来源整理工具
tests/          离线测试
licenses/       上游许可证原文
```

### 适配层返回值

统一用 `checkins.common` 的 `completed()` / `failed()`：

```python
from checkins.common import completed, failed, required

def checkin():
    cookie = required("cookie", "服务登录 Cookie")
    # ... 请求与业务判定 ...
    if 已签到:
        return completed("今日已签到", already=True)
    if 签到成功:
        return completed("签到成功，获得 X 积分")
    return failed("未确认签到，请到官方网页核对")
```

不要把 `requests.Response` 或异常对象直接返回给 App。

### 凭据约定

字段名在 `onecheckin.json` 的 `fields` 声明，脚本通过环境变量读取：

```python
cookie = required("cookie")
token = os.environ.get("token", "")
```

所有凭据在 OneCheckin 本机加密存储，仓库里只存字段名，不存值。

## 上游跟进

上游接口变更时：

1. 只改 `checkins/` 对应函数，不动用户任务配置；
2. 在 `sources.lock.json` 更新上游提交哈希；
3. 增加新响应样本的离线测试；
4. 确认 `entry["id"]` 不变，避免用户任务丢失。

## 合并检查清单

维护者合并前会确认：

- [ ] `python tools/build_catalog.py --check` 通过；
- [ ] `python -m unittest discover -s tests -v` 全部通过；
- [ ] 新增入口在清单中 ID 唯一、脚本路径存在；
- [ ] 无真实凭据、无自动打码、无抢购逻辑；
- [ ] 许可证与来源记录完整；
- [ ] README / 体验说明如实描述验证边界。

## 行为准则

- 不宣传、不诱导大规模传播；低频、保守使用；
- 尊重平台服务条款，使用者自行承担账号风险；
- 提交内容不得包含个人隐私或他人凭据；
- 对失效接口的 PR 同样欢迎，修复往往比新增更有价值。
