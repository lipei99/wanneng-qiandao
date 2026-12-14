# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点参考 OreosLab/checkinpanel（MIT，ck_glados.py / ck_haidilao.py），
# 只保留签到本身：去掉青龙面板的 env 读取、通知发送与流量统计。
"""GLaDOS 与海底捞会员签到。"""
from checkins.common import completed, failed, number, required


def glados():
    cookie = required("cookie", "GLaDOS 登录 Cookie")
    headers = {
        "cookie": cookie,
        "referer": "https://glados.rocks/console/checkin",
        "origin": "https://glados.rocks",
        "user-agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"
        ),
        "content-type": "application/json;charset=UTF-8",
    }
    import requests

    session = requests.Session()
    session.trust_env = False
    response = session.post(
        "https://glados.rocks/api/user/checkin", headers=headers, json={"token": "glados.network"}, timeout=(10, 20)
    )
    if not 200 <= response.status_code < 300:
        return failed(f"GLaDOS 签到接口返回 HTTP {response.status_code}，请检查 Cookie 或稍后重试")
    payload = response.json()
    message = str(payload.get("message") or "")
    if message == "没有权限":
        return failed("GLaDOS Cookie 已失效，请重新登录后复制 Cookie")
    if not message:
        return failed("GLaDOS 未返回签到说明，尚未确认签到结果，请到官方控制台核对")
    code = number(payload.get("code"))
    points = number(payload.get("points"))
    if code not in (None, 0):
        return failed(f"GLaDOS 签到被拒绝：{message}")
    # 重复签到时接口同样返回 message，points 为 0 表示本轮没有新增流量。
    already = points == 0 or "已经签到" in message
    return completed(f"GLaDOS 签到：{message}", already=already)


def haidilao():
    openid = required("openid", "海底捞 openId")
    uid = required("uid", "海底捞 uid")
    import requests

    base = "https://superapp-public.kiwa-tech.com/"
    headers = {
        "appId": "15",
        "content-type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 15_5 like Mac OS X) AppleWebKit/605.1.15 "
            "(KHTML, like Gecko) Mobile MicroMessenger NetType/4G Language/en miniProgram"
        ),
        "Referer": "https://servicewechat.com/wx1ddeb67115f30d1a/14/page-frame.html",
    }
    session = requests.Session()
    session.trust_env = False
    login = session.post(
        f"{base}login/thirdCommLogin",
        headers=headers,
        json={"openId": openid, "country": "CN", "uid": uid, "type": 1, "codeType": 1},
        timeout=(10, 20),
    ).json()
    if not login.get("success"):
        return failed("海底捞登录失败，请重新获取 openId 与 uid")
    data = login.get("data") or {}
    token = str(data.get("token") or "")
    if not token:
        return failed("海底捞登录未返回令牌，请重新获取 openId 与 uid")
    headers["_HAIDILAO_APP_TOKEN"] = token
    headers["ReqType"] = "APPH5"
    headers["Referer"] = f"{base}app-sign-in/?SignInToken={token}&source=MiniApp"
    signin = session.post(
        f"{base}activity/wxapp/signin/signin", headers=headers, json={"signinSource": "MiniApp"}, timeout=(10, 20)
    ).json()
    if "请勿重复操作" in str(signin.get("msg") or ""):
        return completed("海底捞今日已签到", already=True)
    fragment = session.post(f"{base}activity/wxapp/signin/queryFragment", headers=headers, timeout=(10, 20)).json()
    if not fragment.get("success"):
        return failed("海底捞已提交签到，但未确认碎片到账，请到官方小程序核对")
    total = (fragment.get("data") or {}).get("total")
    return completed(f"海底捞签到成功，碎片余额 {total}")


def wps():
    cookie = required("cookie", "WPS 登录 Cookie")
    import requests

    headers = {
        "Cookie": cookie,
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/46.0.2486.0 Safari/537.36 Edge/13.10586"
        ),
    }
    session = requests.Session()
    session.trust_env = False
    probe = session.get("https://vip.wps.cn/sign/mobile/v3/get_data", headers=headers, timeout=(10, 20))
    if "会员登录" in probe.text:
        return failed("WPS Cookie 已失效，请重新登录后复制 Cookie")
    if (probe.json().get("data") or {}).get("is_sign"):
        return completed("WPS 今日已签到", already=True)
    response = session.post("https://vip.wps.cn/sign/v2", headers=headers, data={"platform": "8"}, timeout=(10, 20))
    try:
        result = str(response.json().get("result") or "")
    except ValueError:
        return failed("WPS 返回格式异常，请重新登录或检查官方签到页")
    if result == "ok":
        return completed("WPS 签到成功")
    if result == "error":
        return failed("WPS 要求输入图形验证码，请在官方网页手动签到一次")
    return failed(f"WPS 未确认签到：{result or '空结果'}")
