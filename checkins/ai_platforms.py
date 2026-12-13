# SPDX-License-Identifier: AGPL-3.0-only
# 依据 Agent2Providers 的签到链路适配；来源与版本见 sources.lock.json。
from datetime import datetime, timedelta, timezone
import time
from urllib.parse import quote
import uuid

from checkins.common import Api, CheckinError, completed, failed, number, required, value


def beijing_day():
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def modelscope(international=False):
    base = "https://www.modelscope.ai" if international else "https://modelscope.cn"
    cookie = value("cookie") or "m_session_id=" + required("token", "魔搭访问令牌或网页登录 Cookie")
    api = Api(base, {"Cookie": cookie})

    def site(path):
        payload = api.request("GET", path)
        flag = payload.get("Success", payload.get("success"))
        code = payload.get("Code", payload.get("code"))
        if (flag is not None and flag is not True) or (code is not None and number(code) not in (0, 200)):
            raise CheckinError("魔搭业务接口拒绝请求，请检查令牌所属地区与有效期")
        data = payload.get("Data", payload.get("data"))
        if not isinstance(data, dict):
            raise CheckinError("魔搭响应缺少业务数据，未确认签到")
        return data

    def ledger(day):
        grants = []
        for page in range(1, 11):
            data = site(f"/openapi/v1/magicubes/transactions?page={page}&page_size=50")
            records = data.get("records")
            if not isinstance(records, list):
                raise CheckinError("魔粒流水格式无法识别，未触发签到")
            dates = []
            for row in records:
                if not isinstance(row, dict) or not isinstance(row.get("gmt_created"), str) or not row.get("type"):
                    raise CheckinError("魔粒流水缺少日期或类型，无法核对到账")
                date = row["gmt_created"][:10]
                datetime.strptime(date, "%Y-%m-%d")
                dates.append(date)
                amount = number(row.get("total_amount"))
                if date == day and row["type"] == "EARN" and row.get("rule_key") == "daily_active" and amount is not None and amount > 0:
                    grants.append(amount)
            if len(records) < 50 or any(date < day for date in dates):
                return grants, True
        return grants, False

    day = beijing_day()
    before, full = ledger(day)
    if before:
        return completed(f"今日签到流水已确认：{sum(before):g} 魔粒", already=True)
    if not full:
        return failed("当日魔粒流水尚未读全，未触发签到，请稍后再试")
    site("/api/v1/users/login/info")
    for attempt in range(3):
        if attempt:
            time.sleep(2)
        after, _ = ledger(beijing_day())
        if after:
            return completed(f"签到已确认，当日 daily_active 发放 {sum(after):g} 魔粒")
    return failed("已触达魔搭登录接口，但当日 daily_active 流水尚未确认，请稍后查询")


def workbuddy():
    endpoint = value("endpoint", "https://www.workbuddy.cn").rstrip("/")
    if endpoint not in {"https://www.workbuddy.cn", "https://copilot.tencent.com", "https://wb.tencentbuddy.com"}:
        raise CheckinError("WorkBuddy 国内版端点无效，请使用官方国内站点")
    headers = {
        "Authorization": "Bearer " + required("access_token", "WorkBuddy accessToken"),
        "X-User-Id": required("uid", "WorkBuddy 用户 ID"),
        "X-Requested-With": "XMLHttpRequest", "X-Product": "SaaS",
        "X-Request-ID": str(uuid.uuid4()),
        "User-Agent": "WorkBuddy/5.9.3 WorkBuddy/5.9.3 CLI/2.165.0",
    }
    for field, name in (("domain", "X-Domain"), ("enterprise_id", "X-Enterprise-Id"), ("department", "X-Department-Info")):
        if value(field):
            headers[name] = value(field)
    if value("enterprise_id"):
        headers["X-Tenant-Id"] = value("enterprise_id")
    api = Api(endpoint, headers)
    payload = api.request("POST", "/v2/billing/meter/daily-checkin", allowed=(400, 409), json={})
    data = payload.get("data")
    if number(payload.get("code")) == 0 and isinstance(data, dict):
        points = next((number(data[key]) for key in ("points", "credit", "reward_points", "rewardPoints", "daily_points") if key in data), None)
        checked = any(data.get(key) is True for key in ("checked_in", "checkedIn", "is_checked_in", "isCheckedIn", "signed", "is_signed"))
        if checked or points is not None and points > 0:
            return completed("WorkBuddy 签到已确认" + (f"，领取 {points:g} 积分" if points is not None and points > 0 else ""))
        return failed("WorkBuddy 接口已响应，但缺少完成标记和正奖励，尚未确认签到")
    message = str(payload.get("msg") or payload.get("message") or "")
    if not any(word in message for word in ("可能", "未能", "失败", "未签到", "未领取")) and any(word in message for word in ("已签到", "已领取")):
        return completed("WorkBuddy 今日已签到", already=True)
    return failed("WorkBuddy 未确认签到，请检查国内版登录态、活动资格或更新订阅")


def loomy():
    api = Api("https://loomyad.xunfei.cn", {"token": required("session", "Loomy 登录 session"), "Authorization": "Bearer " + required("session")})
    payload = api.request("POST", "/api/v1/points/first-login", json={})
    if payload.get("code") != "000000":
        return failed("Loomy 未确认积分刷新，请更新登录 session 或在官方客户端检查活动")
    data = payload.get("data")
    daily = number(data.get("dailyBalance")) if isinstance(data, dict) else None
    return completed("Loomy 每日赠送积分已刷新（接口按日幂等）" + (f"，当前 {daily:g}" if daily is not None else ""))


def astudio():
    cookie = required("cookie", "AStudio 网页 Cookie（含 token 和 account_id）")
    api = Api("https://agent.xfyun.cn/xingchen-studio", {"Cookie": cookie, "studioVersion": value("studio_version", "3.5.1"), "clientType": "21"})

    def studio(method, path):
        payload = api.request(method, "/" + path)
        if payload.get("flag") is not True or number(payload.get("code")) != 0 or not isinstance(payload.get("data"), dict):
            raise CheckinError("AStudio 网页会话或业务状态无效，请重新登录后再试")
        return payload["data"]

    config = studio("GET", "membership/plan-config")
    if config.get("dailyLoginEnabled") is not True:
        return failed("AStudio 当前未明确开启每日登录奖励，未提交签到")
    before = studio("GET", "points/balance")
    started = studio("POST", "tenant-app/v2/init-app")
    if started.get("banned") is not False:
        return failed("AStudio 每日登录未返回正常账号状态，请打开官方客户端检查")
    time.sleep(2.5)
    after = studio("GET", "points/balance")
    rewards = []
    for field, label in (("totalBalance", "通用积分"), ("sparkTotalBalance", "星火积分")):
        first, last = number(before.get(field)), number(after.get(field))
        if first is not None and last is not None and first >= 0 and last > first:
            rewards.append(f"{label} +{last - first:g}")
    return completed("每日登录奖励已到账：" + "，".join(rewards)) if rewards else failed("每日登录已执行，尚未观测到新增积分；可能今日已领取或正在入账，请到官方客户端核对")


def lobsterai():
    token = required("access_token", "LobsterAI accessToken")
    api = Api("https://lobsterai-server.youdao.com", {"Authorization": "Bearer " + token, "User-Agent": "LobsterAI/0.1.0"})

    def data(method, path, **kwargs):
        payload = api.request(method, path, **kwargs)
        if number(payload.get("code")) != 0 or not isinstance(payload.get("data"), dict):
            raise CheckinError("LobsterAI 未返回有效业务数据，请更新登录凭据或订阅")
        return payload["data"]

    version = quote(value("client_version", "2026.9.4"), safe="")
    slot = data("GET", f"/api/client-activities/slot?placement=desktop_sidebar&clientVersion={version}&containerApiVersion=2&platform=win32")
    activity = slot.get("activity") or {}
    code, revision = activity.get("activityCode"), number(activity.get("configRevision"))
    if slot.get("slotState") != "available" or not isinstance(code, str) or not code or revision is None:
        return failed("LobsterAI 当前没有可签到的活动或活动修订信息不完整")
    revision = int(revision) if revision.is_integer() else revision
    path = "/api/client-activities/" + quote(code, safe="")

    def context():
        return data("GET", path + "/context?configRevision=" + str(revision))

    before = context()
    state = before.get("state") or {}
    if state.get("claimedToday") is True:
        return completed("LobsterAI 今日已签到", already=True)
    if state.get("claimedToday") is not False or not isinstance(before.get("actions"), list) or "check_in" not in before["actions"]:
        return failed("LobsterAI 当前未明确允许每日签到，未提交领取")
    # 同一账号、活动和日期使用固定键，进程重启后也不会生成另一笔领取。
    key = str(uuid.uuid5(uuid.NAMESPACE_URL, token + ":" + code + ":" + beijing_day()))
    data("POST", path + "/actions/check_in", json={"configRevision": revision, "idempotencyKey": key, "payload": {}})
    after = context()
    if (after.get("state") or {}).get("claimedToday") is not True:
        return failed("LobsterAI 已提交领取，但回查未确认完成；请在官方客户端核对")
    return completed("LobsterAI 签到完成，活动状态已回查确认")
