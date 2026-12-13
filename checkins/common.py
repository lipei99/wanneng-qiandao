# SPDX-License-Identifier: AGPL-3.0-only
"""每个平台独立建会话；跳转不能携带本机签到凭据。"""
import math
import os
from urllib.parse import urlsplit

import requests


class CheckinError(Exception):
    pass


def value(key, default=""):
    return os.environ.get(key, default).strip()


def required(key, label=None):
    text = value(key)
    if not text:
        raise CheckinError(f"请填写本机签到凭据：{label or key}")
    return text


def number(raw):
    if isinstance(raw, bool) or not isinstance(raw, (int, float, str)):
        return None
    try:
        result = float(raw)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def completed(message, already=False):
    return {"success": True, "message": message, "alreadyCompleted": already}


def failed(message):
    return {"success": False, "message": message}


class Api:
    def __init__(self, base, headers=None):
        parsed = urlsplit(base)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise CheckinError("站点地址必须为 HTTPS，且不能包含密码、查询参数或片段")
        self.base = base.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update({"Accept": "application/json", "User-Agent": "OneCheckin/0.3"})
        self.session.headers.update(headers or {})

    def request(self, method, path, allowed=(), **kwargs):
        if not path.startswith("/") or path.startswith("//"):
            raise CheckinError("签到接口路径无效")
        response = self.session.request(method, self.base + path, timeout=(10, 20), allow_redirects=False, **kwargs)
        if response.status_code == 401:
            raise CheckinError("登录态已失效，请重新登录或更新本机签到凭据")
        if response.status_code == 403:
            raise CheckinError("平台拒绝请求，请在官方网页检查账号权限或完成人工验证")
        if not 200 <= response.status_code < 300 and response.status_code not in allowed:
            raise CheckinError(f"签到接口返回 HTTP {response.status_code}，请检查服务状态与登录资料")
        if len(response.content) > 2 * 1024 * 1024:
            raise CheckinError("签到响应超过 2MB，未处理")
        try:
            payload = response.json()
        except ValueError:
            raise CheckinError("平台返回的不是 JSON，请打开官方网页检查登录或验证码") from None
        if not isinstance(payload, dict):
            raise CheckinError("平台返回的业务结果格式无法识别")
        return payload


def run(action):
    try:
        result = action()
        if not isinstance(result, dict) or not isinstance(result.get("success"), bool):
            return failed("适配器未返回明确的签到结果")
        return result
    except CheckinError as exc:
        return failed(str(exc))
    except requests.RequestException:
        return failed("网络请求未完成；领取可能已提交，请先在官方网页核对结果，避免重复领取")
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        return failed("平台响应与当前适配不一致，尚未确认签到完成，请更新订阅")
