# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点参考 OreosLab/checkinpanel（MIT，ck_csdn.py / ck_juejin.py）与
# agluo/ql-script-hub（MIT，nodeseek_checkin.py）；只保留签到，不抽奖、不统计收益。
"""NodeSeek、CSDN、掘金 社区签到。"""
import random
import time

from checkins.common import CheckinError, completed, failed, required

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
)


def _session():
    import requests

    session = requests.Session()
    session.trust_env = False
    return session


def _json(session, method, url, **kwargs):
    kwargs.setdefault("timeout", (10, 20))
    kwargs.setdefault("allow_redirects", False)
    response = session.request(method, url, **kwargs)
    if not 200 <= response.status_code < 300:
        raise CheckinError(f"接口返回 HTTP {response.status_code}，请检查登录状态或稍后重试")
    try:
        payload = response.json()
    except ValueError:
        raise CheckinError("接口返回的不是 JSON，请重新登录后再试") from None
    if not isinstance(payload, dict):
        raise CheckinError("接口返回格式无法识别，请更新订阅")
    return payload


def nodeseek():
    """NodeSeek 每日签到（鸡腿）。"""
    cookie = required("cookie", "NodeSeek 登录 Cookie")
    headers = {
        "User-Agent": UA,
        "origin": "https://www.nodeseek.com",
        "referer": "https://www.nodeseek.com/board",
        "Content-Type": "application/json",
        "Cookie": cookie,
    }
    session = _session()
    # random 参数是站点用来区分"随机签到"的标记，固定为 false 表示正常签到
    payload = _json(session, "POST", "https://www.nodeseek.com/api/attendance?random=false", headers=headers)
    message = str(payload.get("message") or "")
    if "鸡腿" in message:
        return completed(f"NodeSeek 签到成功：{message}")
    if "已完成签到" in message or "已签到" in message:
        return completed(f"NodeSeek 今日已签到：{message}", already=True)
    if str(payload.get("status")) == "404" or "USER NOT FOUND" in message.upper():
        return failed("NodeSeek Cookie 已失效，请重新登录后复制 Cookie")
    return failed(f"NodeSeek 未确认签到：{message or '接口未返回说明'}")


def csdn():
    """CSDN 每日签到。只签到，不抽奖。"""
    cookie = required("cookie", "CSDN 登录 Cookie")
    session = _session()
    payload = _json(session, "GET", "https://me.csdn.net/api/LuckyDraw_v2/signIn",
                    headers={"User-Agent": UA, "Cookie": cookie})
    if str(payload.get("code")) != "200":
        return failed(f"CSDN 签到被拒绝：{payload.get('msg') or payload.get('message') or '请检查 Cookie'}")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    message = str(data.get("msg") or "").strip()
    if not message:
        return failed("CSDN 未返回签到说明，尚未确认结果，请到官网核对")
    if "已签到" in message or "已经签到" in message:
        return completed(f"CSDN 今日已签到：{message}", already=True)
    return completed(f"CSDN 签到成功：{message}")


def juejin():
    """掘金每日签到。只签到，不抽奖。"""
    cookie = required("cookie", "掘金登录 Cookie")
    session = _session()
    payload = _json(session, "POST", "https://api.juejin.cn/growth_api/v1/check_in",
                    headers={"User-Agent": UA, "Cookie": cookie}, json={})
    err_no = payload.get("err_no")
    message = str(payload.get("err_msg") or "")
    if str(err_no) == "0":
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        points = data.get("sum_point")
        detail = f"，矿石 {points}" if points not in (None, "") else ""
        return completed(f"掘金签到成功{detail}")
    if "already" in message.lower() or "已签到" in message or "已经签到" in message:
        return completed(f"掘金今日已签到：{message}", already=True)
    if err_no in (401, 403) or "登录" in message:
        return failed(f"掘金 Cookie 已失效，请重新登录后复制 Cookie（{message or err_no}）")
    return failed(f"掘金未确认签到：{message or err_no}")


def ikuuu():
    """ikuuu 机场签到：邮箱 + 密码登录后领取流量。"""
    email = required("email", "ikuuu 登录邮箱")
    password = required("passwd", "ikuuu 登录密码")
    base = "https://ikuuu.nl"
    headers = {
        "origin": base,
        "user-agent": UA,
        "referer": f"{base}/user",
        "accept": "application/json, text/plain, */*",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
        "x-requested-with": "XMLHttpRequest",
    }
    session = _session()
    login = _json(session, "POST", f"{base}/auth/login", headers=headers,
                  data={"email": email, "passwd": password})
    if str(login.get("ret")) != "1":
        return failed(f"ikuuu 登录失败：{login.get('msg') or '账号或密码错误'}")
    time.sleep(random.uniform(1, 2))
    checkin = _json(session, "POST", f"{base}/user/checkin", headers=headers)
    message = str(checkin.get("msg") or "")
    if str(checkin.get("ret")) == "1":
        return completed(f"ikuuu 签到成功：{message or '已领取流量'}")
    if "已经签到" in message or "already" in message.lower():
        return completed(f"ikuuu 今日已签到：{message}", already=True)
    return failed(f"ikuuu 未确认签到：{message or '接口未返回说明'}")
