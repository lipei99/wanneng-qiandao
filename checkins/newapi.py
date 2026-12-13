# SPDX-License-Identifier: AGPL-3.0-only
# 依据 all-api-hub 与 QuantumNous/new-api 的公开签到契约适配。
from datetime import datetime

from checkins.common import Api, CheckinError, completed, failed, required, value


def checkin():
    headers = {"New-Api-User": required("user_id", "站点用户 ID")}
    if value("cookie"):
        headers["Cookie"] = value("cookie")
    elif value("access_token"):
        headers["Authorization"] = "Bearer " + value("access_token")
    else:
        raise CheckinError("请填写站点登录 Cookie 或账号访问令牌；模型调用 API Key 不能代替账号登录态")
    api = Api(required("base_url", "New API 站点地址"), headers)
    route = "/api/user/checkin"

    def read_status():
        payload = api.request("GET", route, params={"month": datetime.now().strftime("%Y-%m")})
        data = payload.get("data")
        if payload.get("success") is not True or not isinstance(data, dict) or data.get("enabled") is not True:
            raise CheckinError("站点未开启签到或不兼容 New API 签到协议，请到站点控制台核对")
        stats = data.get("stats")
        if not isinstance(stats, dict) or not isinstance(stats.get("checked_in_today"), bool):
            raise CheckinError("站点缺少当日签到状态，未提交领取")
        return stats["checked_in_today"]

    if read_status():
        return completed("该站点今日已签到", already=True)
    receipt = api.request("POST", route, json={})
    # 验证码失败不能通过重复发送领取请求处理；需要用户在官方网页完成。
    if receipt.get("success") is not True:
        return failed("站点未接受签到，请打开站点控制台完成人工验证，并检查登录态")
    if not read_status():
        return failed("站点已接受请求，但回查尚未确认今日签到，请在站点控制台核对")
    return completed("签到完成，站点当日状态已回查确认")
