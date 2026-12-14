# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点来源：Sitoi/dailycheckin（MIT）；只调用单独的签到接口。
from checkins.common import Api, CheckinError, completed, failed, number, required

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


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


def daily():
    """B 站每日登录奖励（经验 + 硬币）。

    直接请求 /x/member/web/exp/reward 会因缺少 buvid3 被风控返回 412，
    所以先用一个干净会话访问主页拿匿名 Cookie，再带上用户 Cookie 请求。
    """
    cookie = required("cookie", "哔哩哔哩登录 Cookie")
    import requests

    session = requests.Session()
    session.trust_env = False
    session.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": "https://www.bilibili.com/",
        "Origin": "https://www.bilibili.com",
    })
    try:
        session.get("https://www.bilibili.com/", timeout=(10, 20))
    except requests.RequestException:
        # 预热失败不致命：继续尝试，接口会返回明确错误
        pass

    def call(url):
        response = session.get(url, headers={"Cookie": cookie}, timeout=(10, 20), allow_redirects=False)
        if response.status_code == 412:
            raise CheckinError("哔哩哔哩风控拦截（412），请稍后重试或在官方网页手动签到")
        if not 200 <= response.status_code < 300:
            raise CheckinError(f"哔哩哔哩接口返回 HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError:
            raise CheckinError("哔哩哔哩返回的不是 JSON，请重新登录后再试") from None
        if not isinstance(payload, dict):
            raise CheckinError("哔哩哔哩返回格式无法识别，请更新订阅")
        return payload

    nav = call("https://api.bilibili.com/x/web-interface/nav")
    if number(nav.get("code")) == -101 or not (nav.get("data") or {}).get("isLogin"):
        return failed("哔哩哔哩 Cookie 已失效，请重新登录后复制 Cookie")

    reward = call("https://api.bilibili.com/x/member/web/exp/reward")
    if number(reward.get("code")) != 0:
        return failed(f"哔哩哔哩每日奖励未确认：{reward.get('message') or reward.get('code')}")
    data = reward.get("data") if isinstance(reward.get("data"), dict) else {}
    login = data.get("login")
    coins = number(data.get("coins"))
    if login is True:
        return completed("哔哩哔哩今日已领取登录奖励", already=True)
    detail = "登录奖励已领取"
    if coins is not None:
        detail += f"，硬币 +{int(coins)}"
    return completed(f"哔哩哔哩{detail}")
