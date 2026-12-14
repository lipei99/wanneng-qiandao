# SPDX-License-Identifier: AGPL-3.0-only
# UC 网盘与夸克同属阿里系，成长/签到接口结构一致（pc-api.uc.cn）。
# 移动云盘（139）链路参考 deeplee/personal-scripts（MIT，139_yunduo.py）：
# Basic token -> SSO token -> JWT -> H5 云朵中心签到。
"""UC 网盘与中国移动云盘（139 云盘）签到。"""
import json
import random
import time
import urllib.parse

from checkins.common import CheckinError, completed, failed, number, required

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
    if response.status_code == 401:
        raise CheckinError("登录态已失效，请重新登录后更新凭据")
    if not 200 <= response.status_code < 300:
        raise CheckinError(f"接口返回 HTTP {response.status_code}，请稍后重试")
    try:
        payload = response.json()
    except ValueError:
        raise CheckinError("接口返回的不是 JSON，请重新登录后再试") from None
    if not isinstance(payload, dict):
        raise CheckinError("接口返回格式无法识别，请更新订阅")
    return payload


def uc():
    """UC 网盘每日领空间。"""
    cookie = required("cookie", "UC 网盘登录 Cookie")
    session = _session()
    headers = {"content-type": "application/json", "cookie": cookie, "User-Agent": UA}
    params = {"pr": "ucpro", "fr": "pc", "uc_param_str": ""}

    growth = _json(session, "GET", "https://pc-api.uc.cn/1/clouddrive/capacity/growth/info",
                   headers=headers, params=params)
    data = growth.get("data") if isinstance(growth.get("data"), dict) else None
    if not data:
        message = str(growth.get("message") or "")
        if "login" in message.lower() or str(growth.get("status")) == "401":
            return failed("UC 网盘 Cookie 已失效，请重新登录后复制 Cookie")
        return failed(f"UC 网盘未返回成长信息：{message or '未知响应'}")

    cap = data.get("cap_sign") if isinstance(data.get("cap_sign"), dict) else {}
    progress = f"{cap.get('sign_progress')}/{cap.get('sign_target')}"
    if cap.get("sign_daily"):
        reward = number(cap.get("sign_daily_reward")) or 0
        return completed(f"UC 网盘今日已签到，+{int(reward / 1024 / 1024)}MB，连签 {progress}", already=True)

    sign = _json(session, "POST", "https://pc-api.uc.cn/1/clouddrive/capacity/growth/sign",
                 headers=headers, params=params, json={"sign_cyclic": True})
    signed = sign.get("data") if isinstance(sign.get("data"), dict) else None
    if not signed:
        return failed(f"UC 网盘签到未确认：{sign.get('message') or '接口未返回奖励'}")
    reward = number(signed.get("sign_daily_reward")) or 0
    if reward <= 0:
        return failed("UC 网盘未返回正数奖励，请到官方 App 核对是否已签到")
    return completed(f"UC 网盘签到成功，+{int(reward / 1024 / 1024)}MB，连签 {(number(cap.get('sign_progress')) or 0) + 1}/{cap.get('sign_target')}")


# ---------------------------------------------------------------------------
# 中国移动云盘（139 云盘）云朵签到
# ---------------------------------------------------------------------------
SSO_URL = "https://yun.139.com/orchestration/auth-rebuild/token/v1.0/querySpecToken"
JWT_URL = "https://caiyun.feixin.10086.cn/portal/auth/tyrzLogin.action"
H5_BASE = "https://m.mcloud.139.com/ycloud"
H5_INFO = f"{H5_BASE}/signin/page/infoV3"
H5_SIGN = f"{H5_BASE}/signin/page/startSignIn"
MARKET_NAME = "mcloud"


def _basic_token(phone, auth):
    """用户填的可能是完整的 Basic xxx，也可能只是 base64 串。"""
    auth = (auth or "").strip()
    if auth.lower().startswith("basic "):
        return auth
    return "Basic " + auth


def _h5_headers(jwt):
    return {
        "jwttoken": jwt,
        "activityid": MARKET_NAME,
        "deviceid": f"onecheckin_{random.randint(100000, 999999)}",
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://m.mcloud.139.com/",
        "Referer": "https://m.mcloud.139.com/",
        "User-Agent": UA,
    }


def _signed_today(info):
    """infoV3 的 cal 里 d=今天、currentMonth=1 且 s 为真表示已签到。"""
    for item in info.get("cal") or []:
        if not isinstance(item, dict):
            continue
        if item.get("d") == int(time.strftime("%d")) and item.get("currentMonth") == 1:
            return bool(item.get("s"))
    return None


def yun139():
    """中国移动云盘每日签到领云朵/AI豆。只签到，不做上传、互动礼与兑换。"""
    phone = required("phone", "移动云盘手机号")
    auth = required("auth", "移动云盘 Authorization（Basic 开头，可从网页请求头复制）")
    basic = _basic_token(phone, auth)
    session = _session()

    sso = _json(session, "POST", SSO_URL,
                headers={"Authorization": basic, "Content-Type": "application/json;charset=UTF-8"},
                json={"toSourceId": "001005", "account": phone,
                      "commonAccountInfo": {"account": phone, "accountType": 1}})
    if not sso.get("success") and str(sso.get("code")) != "0":
        return failed(f"移动云盘换票失败：{sso.get('message') or sso.get('code')}，请重新复制 Authorization")
    sso_token = (sso.get("data") or {}).get("token")
    if not sso_token:
        return failed("移动云盘换票未返回 token，请重新复制 Authorization")

    jwt_payload = _json(session, "GET", JWT_URL + "?ssoToken=" + urllib.parse.quote(sso_token, safe=""),
                        headers={"Authorization": basic})
    if str(jwt_payload.get("code")) != "0":
        return failed(f"移动云盘换取登录态失败：{jwt_payload.get('msg') or jwt_payload.get('code')}")
    jwt = (jwt_payload.get("result") or {}).get("token")
    if not jwt:
        return failed("移动云盘未返回登录态 token，请重新复制 Authorization")

    info = _json(session, "GET", H5_INFO, headers=_h5_headers(jwt))
    if str(info.get("code")) != "0":
        return failed(f"移动云盘查询签到状态失败：{info.get('msg') or info.get('code')}")
    state = info.get("result") or {}
    if _signed_today(state):
        points = state.get("beforeTotal")
        return completed(f"移动云盘今日已签到，当前云朵 {points}" if points is not None else "移动云盘今日已签到", already=True)

    result = _json(session, "GET", H5_SIGN, headers=_h5_headers(jwt))
    if str(result.get("code")) != "0":
        message = str(result.get("msg") or result.get("code"))
        if "已签到" in message or "已经" in message:
            return completed(f"移动云盘今日已签到：{message}", already=True)
        return failed(f"移动云盘签到未确认：{message}")
    data = result.get("result") or {}
    gained = number(data.get("signInPoints"))
    total = data.get("todaySignIn") if data.get("todaySignIn") is not None else data.get("total")
    if gained is not None and gained <= 0:
        return failed("移动云盘未返回正数奖励，请到官方 App 核对是否已签到")
    detail = f"，+{int(gained)} 云朵" if gained else ""
    if total not in (None, ""):
        detail += f"，累计 {total}"
    return completed(f"移动云盘签到成功{detail}")
