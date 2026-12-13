# SPDX-License-Identifier: AGPL-3.0-only
# 依据 Agent2Providers/raccoon 的 daily_grant 流水核对适配。
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from checkins.ai_platforms import beijing_day
from checkins.common import Api, CheckinError, completed, failed, number, required, value


def checkin():
    token = required("access_token", "小浣熊访问令牌").removeprefix("Bearer ").strip()
    headers = {"Authorization": "Bearer " + token}
    org = value("org_code")
    if org:
        headers["X-Org-Code"] = org
    api = Api("https://xiaohuanxiong.com", headers)

    def get(path, **kwargs):
        payload = api.request("GET", path, **kwargs)
        if number(payload.get("code")) != 0 or not isinstance(payload.get("data"), dict):
            raise CheckinError("小浣熊业务状态无法确认，请更新登录态或订阅")
        return payload["data"]

    def ledger():
        total, cursor, seen = 0.0, "", set()
        day = beijing_day()
        for _ in range(5):
            query = {"paging.limit": 20, "type": "all"}
            if cursor:
                query["cursor"] = cursor
            data = get("/api/web/points/v2/bills?" + urlencode(query))
            items = data.get("items")
            if not isinstance(items, list):
                raise CheckinError("小浣熊积分账单缺少 items，无法确认每日发放")
            previous = False
            for row in items:
                raw = row.get("grant_at", row.get("created_at"))
                if not isinstance(raw, str):
                    raise CheckinError("小浣熊积分账单缺少时间，无法确认每日发放")
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                date = parsed.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d") if parsed.tzinfo else parsed.strftime("%Y-%m-%d")
                previous |= date < day
                daily = row.get("biz_type") == "daily_grant" or row.get("biz_type") is None and row.get("event_name") == "每日积分发放"
                points = number(row.get("points"))
                if date == day and daily and points is not None and points > 0:
                    total += points
            paging = data.get("paging", {})
            next_cursor = data.get("next_cursor", data.get("cursor", paging.get("next_cursor", paging.get("cursor", ""))))
            more = data.get("has_more", paging.get("has_more", bool(next_cursor)))
            if previous or not items or more is False:
                return total
            if not isinstance(next_cursor, str) or not next_cursor or next_cursor in seen:
                raise CheckinError("小浣熊积分账单分页不完整，无法确认结果")
            seen.add(next_cursor)
            cursor = next_cursor
        raise CheckinError("小浣熊当日账单超过分页上限，请到官方客户端核对")

    before = ledger()
    if before > 0:
        return completed(f"小浣熊今日发放已确认：{before:g} 积分", already=True)
    path = "/api/web/org/user/office/v1/setting_info" if org else "/api/web/office/v3/setting_info"
    get(path, headers={"X-Client-Name": "raccoon-work", "X-Client-Platform": "desktop-windows", "X-Client-Version": value("client_version", "v1.1.5"), "X-Raccoon-Language": "zh"})
    after = ledger()
    return completed(f"小浣熊每日积分已入账：{after:g}") if after > 0 else failed("已触达小浣熊每日发放入口，但今日 daily_grant 账单尚未确认")
