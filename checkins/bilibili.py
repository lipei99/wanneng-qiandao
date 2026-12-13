# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点来源：Sitoi/dailycheckin（MIT）；只调用单独的签到接口。
from checkins.common import Api, completed, failed, number, required


def live():
    api = Api("https://api.live.bilibili.com", {"Cookie": required("cookie", "哔哩哔哩登录 Cookie"), "Referer": "https://live.bilibili.com/"})
    payload = api.request("GET", "/xlive/web-ucenter/v1/sign/DoSign")
    if number(payload.get("code")) == 1011040:
        return completed("哔哩哔哩直播今日已签到", already=True)
    if number(payload.get("code")) == 0 and isinstance(payload.get("data"), dict) and payload["data"].get("hadSignDays") is not None:
        return completed("哔哩哔哩直播签到成功")
    return failed("哔哩哔哩直播未确认签到，请重新登录或检查官方签到页")


def manga():
    api = Api("https://manga.bilibili.com", {"Cookie": required("cookie", "哔哩哔哩登录 Cookie"), "Referer": "https://manga.bilibili.com/"})
    payload = api.request("POST", "/twirp/activity.v1.Activity/ClockIn", data={"platform": "android"})
    if number(payload.get("code")) == 0:
        return completed("哔哩哔哩漫画签到成功")
    if payload.get("msg") == "clockin clockin is duplicate":
        return completed("哔哩哔哩漫画今日已签到", already=True)
    return failed("哔哩哔哩漫画未确认签到，请重新登录或检查官方签到页")
