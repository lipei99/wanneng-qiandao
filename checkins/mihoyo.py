# SPDX-License-Identifier: AGPL-3.0-only
# 签到端点与签名参考 Marchen-orz/MiyoQian（MIT）与 Womsxd/MihoyoBBSTools（MIT）；
# 只保留"游戏社区签到"与"国际服社区签到"，不含米游币、云游戏、商品兑换与打码。
"""米游社（国服）与 HoYoLAB（国际服）游戏社区签到。

设计边界：
- 国服：网页 cookie（ltoken_v2 / cookie_token_v2）鉴权，带 DS 签名，不需要 App 设备头；
  cookie_token_v2 只有 48 小时有效期，所以每次签到前先用 stoken 换一组新凭证。
- 国际服：只要 cookie，无 DS 签名，接口按 HoYoLAB 活动页整理。
- 两种模式都要求"明确业务成功"，HTTP 2xx、retcode 为 0 但奖励未知时按未确认处理。
"""
import hashlib
import json
import random
import re
import string
import time

from checkins.common import CheckinError, completed, failed, required, value

BBS_VERSION = "2.106.2"
PASSPORT_SDK_VERSION = "2.44.0"
PASSPORT_APP_ID = "bll8iq97cem8"

# K2：与 BBS_VERSION 配套，错配时部分接口返回 -10001
BBS_WEB_SALT = "G1ktdwFL4IyGkHuuWSmz0wUe9Db9scyK"
PASSPORT_X4_SALT = "xV8v4Qu54lUKrEYFZkJhB8cuOh9Asafs"
PASSPORT_EXCHANGE_SALT = "JwYDpKvLj6MrMqqYU6jTKF17KNO2PXoS"

TAKUMI_API = "https://api-takumi.mihoyo.com"
ZZZ_ACT_API = "https://act-nap-api.mihoyo.com"
PASSPORT_API = "https://passport-api.mihoyo.com"
TOKEN_EXCHANGE_URL = f"{PASSPORT_API}/account/ma-cn-session/app/exchange"
ACCOUNT_ROLES_URL = f"{TAKUMI_API}/binding/api/getUserGameRolesByCookie"

# 签到接口按游戏分路径（/event/luna/<signgame>/...），并必须带同名 x-rpc-signgame 头；
# 旧的不带游戏段的 /event/luna/... 正在灰度下线，部分账号会返回 -500001。
GAMES = {
    "genshin": {"name": "原神", "game_biz": "hk4e_cn", "act_id": "e202311201442471", "api": TAKUMI_API, "signgame": "hk4e"},
    "starrail": {"name": "崩坏：星穹铁道", "game_biz": "hkrpg_cn", "act_id": "e202304121516551", "api": TAKUMI_API, "signgame": "hkrpg"},
    "zzz": {"name": "绝区零", "game_biz": "nap_cn", "act_id": "e202406242138391", "api": ZZZ_ACT_API, "signgame": "zzz"},
    "honkai3rd": {"name": "崩坏3", "game_biz": "bh3_cn", "act_id": "e202306201626331", "api": TAKUMI_API, "signgame": "bh3"},
    "tears": {"name": "未定事件簿", "game_biz": "nxx_cn", "act_id": "e202202251749321", "api": TAKUMI_API, "signgame": "nxx"},
    "honkai2": {"name": "崩坏学园2", "game_biz": "bh2_cn", "act_id": "e202203291431091", "api": TAKUMI_API, "signgame": "bh2"},
    "planet": {"name": "星布谷地", "game_biz": "hyg_cn", "act_id": "e202611241658231", "api": TAKUMI_API, "signgame": "hyg"},
}

# 国际服（HoYoLAB）只靠 cookie 鉴权，不需要 DS 与设备头。崩坏学园2 国际服没有签到活动。
OS_HK4E_API = "https://sg-hk4e-api.hoyolab.com"
OS_PUBLIC_API = "https://sg-public-api.hoyolab.com"
OS_ACT_ORIGIN = "https://act.hoyolab.com"
OS_LANG = "zh-cn"
OS_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)
OS_GAMES = {
    "genshin": {"name": "原神", "act_id": "e202102251931481", "base": f"{OS_HK4E_API}/event/sol", "signgame": "hk4e"},
    "starrail": {"name": "崩坏：星穹铁道", "act_id": "e202303301540311", "base": f"{OS_PUBLIC_API}/event/luna/hkrpg/os", "signgame": "hkrpg"},
    "zzz": {"name": "绝区零", "act_id": "e202406031448091", "base": f"{OS_PUBLIC_API}/event/luna/zzz/os", "signgame": "zzz"},
    "honkai3rd": {"name": "崩坏3", "act_id": "e202110291205111", "base": f"{OS_PUBLIC_API}/event/mani", "signgame": "bh3"},
    "tears": {"name": "未定事件簿", "act_id": "e202202281857121", "base": f"{OS_PUBLIC_API}/event/luna/nxx/os", "signgame": "nxx"},
}

ALREADY_SIGNED = -5003
CAPTCHA_RETCODE = 1034
INVALID_COOKIE = (-100, 10001, 10103)
NO_GAME_ACCOUNT = (-1073, -10002)

DEFAULT_UA = (
    "Mozilla/5.0 (Linux; Android 13; 2211133C) AppleWebKit/537.36 (KHTML, like Gecko) "
    f"Version/4.0 Chrome/103.0.5060.129 Mobile Safari/537.36 miHoYoBBS/{BBS_VERSION}"
)


# ---------------------------------------------------------------------------
# 签名
# ---------------------------------------------------------------------------
def _md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


def _random_text(length):
    return "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(length))


def ds_web():
    """网页签到用的 DS（K2 web salt）。"""
    t = str(int(time.time()))
    r = _random_text(6)
    return f"{t},{r},{_md5(f'salt={BBS_WEB_SALT}&t={t}&r={r}')}"


def ds_x4(body):
    """通行证换票用的 DS。"""
    t = str(int(time.time()))
    r = str(random.randint(100000, 200000))
    return f"{t},{r},{_md5(f'salt={PASSPORT_X4_SALT}&t={t}&r={r}&b={body}&q=')}"


def ds_exchange(body):
    t = str(int(time.time()))
    r = _random_text(6)
    return f"{t},{r},{_md5(f'salt={PASSPORT_EXCHANGE_SALT}&t={t}&r={r}&b={body}&q=')}"


# ---------------------------------------------------------------------------
# Cookie
# ---------------------------------------------------------------------------
def cookie_value(cookie, names):
    for name in names:
        match = re.search(rf"(?:^|;\s*){re.escape(name)}=([^;]+)", cookie)
        if match:
            return match.group(1)
    return ""


def guess_uid(cookie):
    return cookie_value(cookie, ("account_id", "account_id_v2", "ltuid", "ltuid_v2", "login_uid", "stuid"))


def guess_mid(cookie):
    return cookie_value(cookie, ("mid", "account_mid_v2", "ltmid_v2"))


def build_cookie(uid, mid, ltoken, cookie_token):
    return "; ".join([
        f"account_id_v2={uid}", f"account_mid_v2={mid}", f"cookie_token_v2={cookie_token}",
        f"ltmid_v2={mid}", f"ltoken_v2={ltoken}", f"ltuid_v2={uid}",
    ])


def _has_web_cookie(cookie):
    return bool(cookie_value(cookie, ("ltoken_v2", "cookie_token_v2")))


def _headers(cookie, signgame):
    return {
        "Accept": "application/json, text/plain, */*",
        "DS": ds_web(),
        "x-rpc-channel": "miyousheluodi",
        "Origin": "https://act.mihoyo.com",
        "x-rpc-app_version": BBS_VERSION,
        "User-Agent": DEFAULT_UA,
        "x-rpc-client_type": "5",
        "Referer": "https://act.mihoyo.com/",
        "Accept-Language": "zh-CN,en-US;q=0.8",
        "X-Requested-With": "com.mihoyo.hyperion",
        "Cookie": cookie,
        "x-rpc-signgame": signgame,
    }


def refresh_cookie(session, cookie, stoken):
    """用 v2 stoken 换 ltoken_v2 与 cookie_token_v2，重建整条 cookie。

    cookie_token_v2 只有 48 小时，签到接口会拒绝过期的；查角色接口却可能照常放行，
    等 -100 再刷新来不及，所以每轮签到前先换一次。返回 (新 cookie, 是否成功)。
    """
    stoken = (stoken or "").strip()
    mid = guess_mid(cookie)
    uid = guess_uid(cookie)
    if not stoken.startswith("v2_") or not mid or not uid:
        return cookie, False

    def exchange(token_type):
        body = json.dumps(
            {"dst_token_type": token_type, "src_token": {"token": stoken, "token_type": 1}, "mid": mid},
            separators=(",", ":"),
        )
        headers = {
            "content-type": "application/json",
            "DS": ds_exchange(body),
            "user-agent": DEFAULT_UA,
            "x-rpc-app_version": BBS_VERSION,
            "x-rpc-client_type": "2",
            "x-rpc-app_id": PASSPORT_APP_ID,
            "x-rpc-sdk_version": PASSPORT_SDK_VERSION,
        }
        response = session.post(TOKEN_EXCHANGE_URL, data=body.encode("utf-8"), headers=headers, timeout=(10, 20), allow_redirects=False)
        if not 200 <= response.status_code < 300:
            raise CheckinError(f"通行证换票返回 HTTP {response.status_code}，请重新登录米游社")
        payload = response.json()
        if payload.get("retcode") != 0:
            raise CheckinError(f"通行证换票被拒绝：{payload.get('message')}（{payload.get('retcode')}）")
        token = ((payload.get("data") or {}).get("token") or {}).get("token")
        if not token:
            raise CheckinError("通行证换票未返回 token，请重新扫码登录")
        return token

    try:
        ltoken = exchange(2)
        cookie_token = exchange(4)
    except CheckinError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError):
        raise CheckinError("通行证换票返回格式异常，请重新登录米游社") from None
    return build_cookie(uid, mid, ltoken, cookie_token), True


# ---------------------------------------------------------------------------
# 国服游戏社区签到
# ---------------------------------------------------------------------------
def _request(session, method, url, headers, **kwargs):
    response = session.request(method, url, headers=headers, timeout=(10, 20), allow_redirects=False, **kwargs)
    if response.status_code == 401 or response.status_code == 403:
        raise CheckinError("米游社拒绝请求，请重新登录并确认账号状态")
    if not 200 <= response.status_code < 300:
        raise CheckinError(f"米游社接口返回 HTTP {response.status_code}，请稍后重试")
    try:
        payload = response.json()
    except ValueError:
        raise CheckinError("米游社返回的不是 JSON，请重新登录后再试") from None
    if not isinstance(payload, dict):
        raise CheckinError("米游社返回的业务格式无法识别，请更新订阅")
    return payload


def _describe_award(awards, index):
    if not awards:
        return "奖励未知"
    index = min(max(index, 0), len(awards) - 1)
    award = awards[index] if isinstance(awards[index], dict) else {}
    return f"「{award.get('name', '未知')}」x{award.get('cnt', '?')}"


def _sign_one(session, cookie, game_key, game):
    """签一个游戏的全部绑定角色，返回 (成功列表, 失败列表, 跳过列表)。"""
    base = f"{game['api']}/event/luna/{game['signgame']}"
    headers = _headers(cookie, game["signgame"])
    name = game["name"]
    success, failure, skipped = [], [], []

    roles = _request(session, "GET", ACCOUNT_ROLES_URL, headers, params={"game_biz": game["game_biz"]})
    if roles.get("retcode") in INVALID_COOKIE:
        raise CheckinError("米游社登录态已失效，请重新登录")
    role_list = (roles.get("data") or {}).get("list") if roles.get("retcode") == 0 else []
    if not isinstance(role_list, list) or not role_list:
        skipped.append(f"{name} 未找到绑定角色")
        return success, failure, skipped

    awards = []
    home = _request(session, "GET", f"{base}/home", headers, params={"act_id": game["act_id"], "lang": "zh-cn"})
    if home.get("retcode") == 0:
        raw = (home.get("data") or {}).get("awards")
        awards = raw if isinstance(raw, list) else []

    for role in role_list:
        uid = str(role.get("game_uid") or "")
        nickname = str(role.get("nickname") or uid)
        label = f"{name} {nickname}"
        if not uid:
            continue
        info = _request(session, "GET", f"{base}/info", headers, params={
            "act_id": game["act_id"], "region": role.get("region"), "uid": uid, "lang": "zh-cn",
        })
        if info.get("retcode") in INVALID_COOKIE:
            raise CheckinError("米游社登录态已失效，请重新登录")
        data = info.get("data") or {}
        if data.get("first_bind"):
            skipped.append(f"{label} 首次绑定，请先在米游社 App 手动签到一次")
            continue
        day_index = max(int(data.get("total_sign_day") or 1) - 1, 0)
        if data.get("is_sign"):
            success.append(f"{label} 今日已签到 {_describe_award(awards, day_index)}")
            continue
        result = _request(session, "POST", f"{base}/sign", headers, params={"lang": "zh-cn"}, json={
            "act_id": game["act_id"], "region": role.get("region"), "uid": uid,
        })
        code = result.get("retcode")
        if code == ALREADY_SIGNED:
            success.append(f"{label} 今日已签到 {_describe_award(awards, day_index)}")
            continue
        if code == CAPTCHA_RETCODE:
            failure.append(f"{label} 触发人机验证，请在米游社 App 手动签到一次")
            continue
        if code in INVALID_COOKIE:
            raise CheckinError("米游社登录态已失效，请重新登录")
        if code != 0:
            failure.append(f"{label} {result.get('message')}({code})")
            continue
        # 签到接口的 success 表示是否触发风控，不是极验宕机标记
        if (result.get("data") or {}).get("success") == 1 or (result.get("data") or {}).get("is_risk"):
            failure.append(f"{label} 触发人机验证，请在米游社 App 手动签到一次")
            continue
        success.append(f"{label} 签到成功 {_describe_award(awards, day_index + 1)}")
    return success, failure, skipped


def checkin(games_csv=""):
    """国服游戏社区签到总入口。games_csv 为空时签到所有已开启游戏。"""
    cookie = required("cookie", "米游社网页 Cookie")
    stoken = value("stoken")
    if not _has_web_cookie(cookie):
        raise CheckinError("Cookie 缺少 ltoken_v2 / cookie_token_v2，请在米游社网页重新登录后复制整段 Cookie")

    session = _session()
    notes = []
    if stoken:
        try:
            cookie, refreshed = refresh_cookie(session, cookie, stoken)
            notes.append("已用 stoken 刷新 cookie_token_v2" if refreshed else "stoken 不可用，沿用原 Cookie")
        except CheckinError as exc:
            notes.append(f"刷新凭证失败：{exc}；改用原 Cookie")

    only = _parse_games(games_csv)
    success, failure, skipped = [], [], []
    for game_key, game in GAMES.items():
        if only and game_key not in only:
            continue
        try:
            ok, bad, skip = _sign_one(session, cookie, game_key, game)
        except CheckinError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            bad, ok, skip = [f"{game['name']} 返回格式与当前适配不一致，请更新订阅"], [], []
        success.extend(ok)
        failure.extend(bad)
        skipped.extend(skip)
        time.sleep(random.uniform(1, 3))

    return _summary("米游社游戏社区签到", success, failure, skipped, notes)


def _parse_games(csv):
    csv = (csv or "").strip()
    if not csv:
        return None
    names = {name.strip() for name in re.split(r"[,，\s]+", csv) if name.strip()}
    return {key for key, game in GAMES.items() if game["name"] in names or key in names}


def _session():
    import requests

    session = requests.Session()
    session.trust_env = False
    return session


def _summary(title, success, failure, skipped, notes):
    lines = [f"{title}：成功 {len(success)}，失败 {len(failure)}，跳过 {len(skipped)}"]
    lines.extend(notes)
    lines.extend(success)
    lines.extend(f"失败：{item}" for item in failure)
    lines.extend(f"跳过：{item}" for item in skipped)
    message = "\n".join(lines)
    if failure:
        return failed(message)
    if success:
        return completed(message, already=all("已签到" in item for item in success))
    return failed(message + "\n没有可确认的签到结果，请检查游戏开关与角色绑定")


# ---------------------------------------------------------------------------
# 国际服（HoYoLAB）签到
# ---------------------------------------------------------------------------
def hoyolab(games_csv=""):
    cookie = required("cookie", "HoYoLAB Cookie（ltuid_v2 + ltoken_v2）")
    session = _session()
    only = _parse_games(games_csv) or set(OS_GAMES)
    success, failure, skipped = [], [], []
    for game_key, game in OS_GAMES.items():
        if game_key not in only:
            continue
        try:
            ok, bad, skip = _hoyolab_one(session, cookie, game)
        except CheckinError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            ok, bad, skip = [], [f"{game['name']}(国际服) 返回格式与当前适配不一致，请更新订阅"], []
        success.extend(ok)
        failure.extend(bad)
        skipped.extend(skip)
        time.sleep(random.uniform(1, 3))
    return _summary("HoYoLAB 国际服社区签到", success, failure, skipped, [])


def _hoyolab_call(session, cookie, game, endpoint, post=False):
    url = f"{game['base']}/{endpoint}"
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Origin": OS_ACT_ORIGIN,
        "Referer": f"{OS_ACT_ORIGIN}/",
        "User-Agent": OS_UA,
        "x-rpc-signgame": game["signgame"],
        "Cookie": cookie,
    }
    params = {"act_id": game["act_id"], "lang": OS_LANG}
    if post:
        return _request(session, "POST", url, headers, params=params, json={"act_id": game["act_id"]})
    return _request(session, "GET", url, headers, params=params)


def _hoyolab_one(session, cookie, game):
    label = f"{game['name']}(国际服)"
    success, failure, skipped = [], [], []
    info = _hoyolab_call(session, cookie, game, "info")
    code = info.get("retcode")
    if code in INVALID_COOKIE:
        raise CheckinError("HoYoLAB cookie 已失效，请重新复制 ltuid_v2 与 ltoken_v2")
    if code in NO_GAME_ACCOUNT:
        skipped.append(f"{label} 未绑定游戏账号")
        return success, failure, skipped
    if code != 0:
        failure.append(f"{label} {info.get('message')}({code})")
        return success, failure, skipped
    data = info.get("data") or {}
    if data.get("first_bind"):
        skipped.append(f"{label} 首次绑定，请先在 HoYoLAB 网页手动签到一次")
        return success, failure, skipped
    total = int(data.get("total_sign_day") or 1)
    awards = []
    home = _hoyolab_call(session, cookie, game, "home")
    if home.get("retcode") == 0:
        raw = (home.get("data") or {}).get("awards")
        awards = raw if isinstance(raw, list) else []
    if data.get("is_sign"):
        success.append(f"{label} 今日已签到 {_describe_award(awards, total - 1)}")
        return success, failure, skipped
    result = _hoyolab_call(session, cookie, game, "sign", post=True)
    if result.get("retcode") == ALREADY_SIGNED:
        success.append(f"{label} 今日已签到 {_describe_award(awards, total - 1)}")
        return success, failure, skipped
    if result.get("retcode") in INVALID_COOKIE:
        raise CheckinError("HoYoLAB cookie 已失效，请重新复制 ltuid_v2 与 ltoken_v2")
    if result.get("retcode") != 0:
        failure.append(f"{label} {result.get('message')}({result.get('retcode')})")
        return success, failure, skipped
    payload = result.get("data") or {}
    if payload.get("is_risk") or payload.get("success") == 1:
        failure.append(f"{label} 触发人机验证，请到 HoYoLAB 网页手动签到一次")
        return success, failure, skipped
    success.append(f"{label} 签到成功 {_describe_award(awards, total)}")
    return success, failure, skipped
