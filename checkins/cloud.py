# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点参考 agluo/ql-script-hub（MIT，quark_signin.py）与 OreosLab/checkinpanel（MIT，ck_cloud189.py），
# 只保留签到本身：去掉青龙环境变量、随机延迟、通知发送与抽奖以外的附加任务。
"""夸克网盘与天翼云盘签到。"""
import base64
import re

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


def quark():
    """夸克网盘每日领空间。"""
    cookie = required("cookie", "夸克网盘登录 Cookie")
    session = _session()
    headers = {"content-type": "application/json", "cookie": cookie, "User-Agent": UA}

    info = _json(session, "GET", "https://pan.quark.cn/account/info",
                 headers=headers, params={"fr": "pc", "platform": "pc"})
    account = info.get("data") if isinstance(info.get("data"), dict) else None
    if not account:
        return failed("夸克 Cookie 已失效，请重新登录夸克网盘后复制 Cookie")
    nickname = str(account.get("nickname") or "夸克账号")

    growth = _json(session, "GET", "https://drive-m.quark.cn/1/clouddrive/capacity/growth/info",
                   headers=headers, params={"pr": "ucpro", "fr": "pc", "uc_param_str": ""})
    data = growth.get("data") if isinstance(growth.get("data"), dict) else None
    if not data:
        return failed("夸克未返回成长信息，请到官方 App 核对登录状态")
    cap = data.get("cap_sign") if isinstance(data.get("cap_sign"), dict) else {}
    if cap.get("sign_daily"):
        reward = number(cap.get("sign_daily_reward")) or 0
        progress = f"{cap.get('sign_progress')}/{cap.get('sign_target')}"
        return completed(
            f"{nickname} 今日已签到，+{int(reward / 1024 / 1024)}MB，连签 {progress}", already=True)

    sign = _json(session, "POST", "https://drive-m.quark.cn/1/clouddrive/capacity/growth/sign",
                 headers=headers, params={"pr": "ucpro", "fr": "pc", "uc_param_str": ""},
                 json={"sign_cyclic": True})
    signed = sign.get("data") if isinstance(sign.get("data"), dict) else None
    if not signed:
        return failed(f"夸克签到未确认：{sign.get('message') or '接口未返回奖励'}")
    reward = number(signed.get("sign_daily_reward")) or 0
    progress = f"{(number(cap.get('sign_progress')) or 0) + 1}/{cap.get('sign_target')}"
    if reward <= 0:
        return failed("夸克未返回正数奖励，请到官方 App 核对是否已签到")
    return completed(f"{nickname} 签到成功，+{int(reward / 1024 / 1024)}MB，连签 {progress}")


# ---------------------------------------------------------------------------
# 天翼云盘：账号密码登录 + 签到
# ---------------------------------------------------------------------------
_B64MAP = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
_HEXMAP = "0123456789abcdefghijklmnopqrstuvwxyz"


def _b64tohex(text):
    out, e, c = "", 0, 0
    for char in text:
        if char == "=":
            continue
        v = _B64MAP.index(char)
        if e == 0:
            e, out, c = 1, out + _HEXMAP[v >> 2], 3 & v
        elif e == 1:
            e, out, c = 2, out + _HEXMAP[c << 2 | v >> 4], 15 & v
        elif e == 2:
            e, out, c = 3, out + _HEXMAP[c] + _HEXMAP[v >> 2], 3 & v
        else:
            e, out = 0, out + _HEXMAP[c << 2 | v >> 4] + _HEXMAP[15 & v]
    if e == 1:
        out += _HEXMAP[c << 2]
    return out


def _rsa_encrypt(pem, text):
    import rsa

    key = rsa.PublicKey.load_pkcs1_openssl_pem(f"-----BEGIN PUBLIC KEY-----\n{pem}\n-----END PUBLIC KEY-----".encode())
    return _b64tohex(base64.b64encode(rsa.encrypt(str(text).encode(), key)).decode())


def _cloud189_login(session, username, password):
    page = session.get(
        "https://cloud.189.cn/api/portal/loginUrl.action?redirectURL=https://cloud.189.cn/web/redirect.html",
        headers={"User-Agent": UA}, timeout=(10, 20))
    html = page.text

    def grab(pattern, label):
        match = re.search(pattern, html, re.M)
        if not match:
            raise CheckinError(f"天翼云盘登录页结构已变化（缺少{label}），请更新订阅或改用网页手动签到")
        return match.group(1)

    captcha_token = grab(r"captchaToken' value='(.+?)'", "captchaToken")
    lt = grab(r'lt = "(.+?)"', "lt")
    return_url = grab(r"returnUrl = '(.+?)'", "returnUrl")
    param_id = grab(r'paramId = "(.+?)"', "paramId")
    rsa_key = grab(r'j_rsaKey" value="(\S+)"', "RSA 公钥")

    session.headers.update({"lt": lt})
    data = {
        "appKey": "cloud",
        "accountType": "01",
        "userName": "{RSA}" + _rsa_encrypt(rsa_key, username),
        "password": "{RSA}" + _rsa_encrypt(rsa_key, password),
        "validateCode": "",
        "captchaToken": captcha_token,
        "returnUrl": return_url,
        "mailSuffix": "@189.cn",
        "paramId": param_id,
    }
    result = _json(session, "POST", "https://open.e.189.cn/api/logbox/oauth2/loginSubmit.do",
                   data=data, headers={"User-Agent": UA, "Referer": "https://open.e.189.cn/"})
    if str(result.get("result")) != "0":
        raise CheckinError(f"天翼云盘登录失败：{result.get('msg') or '账号或密码错误'}")
    target = str(result.get("toUrl") or "")
    if not target:
        raise CheckinError("天翼云盘登录未返回跳转地址，请稍后重试")
    session.get(target, headers={"User-Agent": UA}, timeout=(10, 20), allow_redirects=True)


def cloud189():
    """天翼云盘签到。只做签到，不抽奖、不做相册备份任务。"""
    username = required("username", "天翼云盘账号")
    password = required("password", "天翼云盘密码")
    session = _session()
    _cloud189_login(session, username, password)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Linux; Android 5.1.1; SM-G930K Build/NRD90M; wv) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Version/4.0 Chrome/74.0.3729.136 Mobile Safari/537.36 "
            "Ecloud/8.6.3 Android/22 clientId/355325117317828 clientModel/SM-G930K "
            "imsi/460071114317824 clientChannelId/qq proVersion/1.0.6"
        ),
        "Referer": "https://m.cloud.189.cn/zhuanti/2016/sign/index.jsp?albumBackupOpened=1",
        "Host": "m.cloud.189.cn",
        "Accept-Encoding": "gzip, deflate",
    }
    import time

    url = ("https://api.cloud.189.cn/mkt/userSign.action?"
           f"rand={round(time.time() * 1000)}&clientType=TELEANDROID&version=8.6.3&model=SM-G930K")
    payload = _json(session, "GET", url, headers=headers)
    if "netdiskBonus" not in payload:
        return failed(f"天翼云盘未返回签到结果：{payload.get('errorCode') or payload.get('res_message') or '未知响应'}")
    bonus = number(payload.get("netdiskBonus")) or 0
    if str(payload.get("isSign")) == "false":
        return completed(f"天翼云盘签到成功，获得 {int(bonus)}M 空间")
    return completed(f"天翼云盘今日已签到，获得 {int(bonus)}M 空间", already=True)
