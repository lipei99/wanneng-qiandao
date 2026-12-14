# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点参考 deeplee/personal-scripts（MIT，netease_music_checkin.py /
# tencent_video_checkin.py / iqiyi_checkin.py）；只保留签到本身，去掉抽奖、多账号轮询与通知。
"""网易云音乐、腾讯视频、爱奇艺签到。"""
import base64
import hashlib
import json
import os
import random
import string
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
    if not 200 <= response.status_code < 300:
        raise CheckinError(f"接口返回 HTTP {response.status_code}，请检查登录状态或稍后重试")
    try:
        payload = response.json()
    except ValueError:
        raise CheckinError("接口返回的不是 JSON，请重新登录后再试") from None
    if not isinstance(payload, dict):
        raise CheckinError("接口返回格式无法识别，请更新订阅")
    return payload


# ---------------------------------------------------------------------------
# 网易云音乐：weapi 双层 AES-128-CBC + RSA
# ---------------------------------------------------------------------------
_WEAPI_MODULUS = (
    "00e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7"
    "b725152b3ab17a876aea8a5aa76d2e417629ec4ee341f56135fccf695280"
    "104e0312ecbda92557c93870114af6c9d05c4f7f0c3685b7a46bee255932"
    "575cce10b424d813cfe4875d3e82047b97ddef52741d546b8e289dc6935b"
    "3ece0462db0a22b8e7"
)
_WEAPI_PUBKEY = "010001"
_WEAPI_NONCE = b"0CoJUm6Qyw8W8jud"
_WEAPI_IV = b"0102030405060708"
WEAPI_SIGN_URL = "https://music.163.com/weapi/point/dailyTask"


def _aes_encrypt(plaintext, key, iv):
    from Crypto.Cipher import AES

    padlen = 16 - (len(plaintext) % 16)
    plaintext = plaintext + bytes([padlen]) * padlen
    return AES.new(key, AES.MODE_CBC, iv).encrypt(plaintext)


def _rsa_encrypt(text):
    value = pow(int.from_bytes(text[::-1], "big"), int(_WEAPI_PUBKEY, 16), int(_WEAPI_MODULUS, 16))
    return format(value, "x").zfill(256)


def weapi_encrypt(plain):
    data = json.dumps(plain, separators=(",", ":")).encode("utf-8")
    secret = base64.b64encode(os.urandom(16)).decode()[:16].encode()
    inner = base64.b64encode(_aes_encrypt(data, _WEAPI_NONCE, _WEAPI_IV)).decode()
    params = base64.b64encode(_aes_encrypt(inner.encode("utf-8"), secret, _WEAPI_IV)).decode()
    return {"params": params, "encSecKey": _rsa_encrypt(secret)}


def netease():
    """网易云音乐每日签到领云贝。"""
    cookie = required("cookie", "网易云音乐登录 Cookie")
    session = _session()
    encrypted = weapi_encrypt({"type": 0})
    headers = {
        "Cookie": cookie,
        "Referer": "https://music.163.com/",
        "Origin": "https://music.163.com",
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    payload = _json(session, "POST", WEAPI_SIGN_URL, headers=headers,
                    data={"params": encrypted["params"], "encSecKey": encrypted["encSecKey"]})
    code = payload.get("code")
    if str(code) == "200":
        points = number(payload.get("point"))
        detail = f"，获得 {int(points)} 云贝" if points else ""
        return completed(f"网易云音乐签到成功{detail}")
    if str(code) == "-2" or "已签到" in str(payload.get("msg") or ""):
        return completed("网易云音乐今日已签到", already=True)
    if str(code) in ("301", "-462"):
        return failed("网易云音乐登录态已失效，请重新登录后复制 Cookie")
    return failed(f"网易云音乐未确认签到：{payload.get('msg') or code}")


# ---------------------------------------------------------------------------
# 腾讯视频：V力值签到
# ---------------------------------------------------------------------------
_TX_CHECKIN = ("https://vip.video.qq.com/rpc/trpc.new_task_system.task_system."
               "TaskSystemObj/Checkin")
_TX_REFERER = "https://film.video.qq.com/x/vip-center/?entry=common&hidetitlebar=1"
_TX_NEED = ("vqq_openid", "vqq_access_token", "main_login")


def tencent_video():
    """腾讯视频每日签到领 V力值。"""
    cookie = required("cookie", "腾讯视频登录 Cookie")
    missing = [key for key in _TX_NEED if f"{key}=" not in cookie]
    if missing:
        return failed(f"腾讯视频 Cookie 缺少字段：{'、'.join(missing)}，请在官网重新登录后复制完整 Cookie")
    session = _session()
    payload = _json(session, "GET", _TX_CHECKIN,
                    headers={"Cookie": cookie, "Referer": _TX_REFERER, "Content-Type": "application/json"})
    if "check_in_score" not in payload:
        return failed("腾讯视频未返回签到分数，Cookie 可能已失效或接口已变更")
    score = number(payload.get("check_in_score"))
    if score is None or score <= 0:
        # 分数为 0 通常是今日已签，但接口没给明确标记，按已签到处理并说明
        return completed("腾讯视频今日已签到（本次未获得 V力值）", already=True)
    return completed(f"腾讯视频签到成功，+{int(score)} V力值")


# ---------------------------------------------------------------------------
# 爱奇艺：自然月签到 + 网页积分签到
# ---------------------------------------------------------------------------
_IQIYI_TASK_URL = "https://community.iqiyi.com/openApi/task/execute"
_IQIYI_SCORE_URL = "https://community.iqiyi.com/openApi/score/add"
_IQIYI_TASK_KEY = "UKobMjDMsDoScuWOfp6F"
_IQIYI_SCORE_KEY = "DO58SzN6ip9nbJ4QkM8H"


def _iqiyi_sign(params, key):
    raw = "|".join(f"{k}={params[k]}" for k in sorted(params))
    return hashlib.md5((raw + "|" + key).encode("utf-8")).hexdigest()


def _iqiyi_cookie(cookie):
    p00001 = p00003 = dfp = ""
    for part in cookie.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        key, val = part.split("=", 1)
        key, val = key.strip(), val.strip()
        if key == "P00001" and not p00001:
            p00001 = val
        elif key == "P00003" and not p00003:
            p00003 = val
        elif key == "__dfp" and not dfp:
            dfp = val.split("@")[0] if "@" in val else val
    return p00001, p00003, dfp


def _iqiyi_call(session, base, params, key, body=None):
    params = dict(params)
    sign = _iqiyi_sign(params, key)
    url = base + "?" + "&".join(
        f"{k}={urllib.parse.quote(str(v), safe='')}" for k, v in params.items()) + "&sign=" + sign
    if body is None:
        return _json(session, "GET", url, headers={"User-Agent": UA})
    return _json(session, "POST", url, headers={"User-Agent": UA, "Content-Type": "application/json"}, json=body)


def iqiyi():
    """爱奇艺自然月签到与积分签到。只签到，不抽奖。"""
    cookie = required("cookie", "爱奇艺登录 Cookie")
    p00001, p00003, dfp = _iqiyi_cookie(cookie)
    if not p00001 or not p00003:
        return failed("爱奇艺 Cookie 缺少 P00001 或 P00003，请重新登录后复制完整 Cookie")
    session = _session()
    qyid = hashlib.md5("".join(random.choices(string.ascii_letters + string.digits, k=16)).encode()).hexdigest()

    task_params = {
        "agentType": "1", "agentversion": "1.0", "appKey": "basic_pcw", "authCookie": p00001,
        "qyid": qyid, "task_code": "natural_month_sign", "timestamp": str(int(time.time() * 1000)),
        "typeCode": "point", "userId": p00003,
    }
    body = {"natural_month_sign": {
        "agentType": "1", "agentversion": "1.0", "authCookie": p00001, "qyid": qyid,
        "taskCode": "iQIYI_mofhr", "verticalCode": "iQIYI",
    }}
    month = _iqiyi_call(session, _IQIYI_TASK_URL, task_params, _IQIYI_TASK_KEY, body)
    notes = []
    if str(month.get("code")) == "A00000":
        sub = month.get("data") if isinstance(month.get("data"), dict) else {}
        if str(sub.get("code")) == "A0000":
            days = sub.get("signDays")
            notes.append("自然月签到成功" + (f"，连签 {days} 天" if days else ""))
        else:
            message = str(sub.get("msg") or "")
            if any(key in message for key in ("已签", "上限", "重复")):
                notes.append(f"自然月已签到：{message}")
            else:
                return failed(f"爱奇艺自然月签到未确认：{message or sub.get('code')}")
    elif str(month.get("code")) == "A00401":
        return failed("爱奇艺 Cookie 已失效（A00401），请重新登录")
    else:
        return failed(f"爱奇艺自然月签到失败：{month.get('message') or month.get('code')}")

    score_params = {
        "agenttype": "1", "agentversion": "0", "appKey": "basic_pca", "appver": "0",
        "authCookie": p00001, "channelCode": "sign_pcw", "dfp": dfp, "scoreType": "1",
        "srcplatform": "1", "typeCode": "point", "userId": p00003, "user_agent": UA,
        "verticalCode": "iQIYI",
    }
    score = _iqiyi_call(session, _IQIYI_SCORE_URL, score_params, _IQIYI_SCORE_KEY)
    if str(score.get("code")) == "A00000":
        data = score.get("data")
        if isinstance(data, list) and data and str((data[0] or {}).get("code")) not in ("A0000", ""):
            message = str((data[0] or {}).get("message") or "")
            if "已签" in message:
                notes.append(f"积分已签到：{message}")
            else:
                notes.append(f"积分签到未确认：{message}")
        else:
            notes.append("积分签到成功")
    elif str(score.get("code")) == "A00401":
        notes.append("积分签到失败：Cookie 已失效")
    else:
        notes.append(f"积分签到未确认：{score.get('message') or score.get('code')}")

    message = "；".join(notes)
    # 自然月签到成功即视为签到完成；只有两项都明确失败才报失败
    success = "成功" in message or "已签到" in message
    return completed(f"爱奇艺 {message}") if success else failed(f"爱奇艺 {message}")
