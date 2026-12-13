# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点参考 Sitoi/dailycheckin（MIT），仅使用访问令牌，不轮换刷新令牌。
from checkins.common import Api, completed, failed, number, required


def checkin():
    api = Api("https://member.aliyundrive.com", {"Authorization": required("access_token", "阿里云盘 access_token")})
    payload = api.request("POST", "/v1/activity/sign_in_list", json={})
    data = payload.get("result")
    if payload.get("success") is not True or not isinstance(data, dict):
        return failed("阿里云盘未确认签到，请重新登录获取访问令牌，并检查官方活动是否开放")
    count = number(data.get("signInCount"))
    logs = data.get("signInLogs")
    if count is None or count < 1 or not count.is_integer() or not isinstance(logs, list):
        return failed("阿里云盘签到记录不完整，尚未确认签到")
    record = next((row for row in logs if isinstance(row, dict) and number(row.get("day")) == count), None)
    if record is None or record.get("status") != "normal":
        return failed("阿里云盘未返回当日有效签到记录，请打开官方签到页核对")
    return completed(f"阿里云盘签到已确认，本月累计 {int(count)} 天")
