# SPDX-License-Identifier: AGPL-3.0-only
"""调用保留 MIT 原文的服务类；将附加活动与签到入口分开。"""
import importlib
import re
from unittest.mock import patch

import requests

from checkins.common import Api, CheckinError, completed, failed, number, required


CLASSES = {"tieba": "Tieba", "baiduwp": "BaiduWP", "enshan": "EnShan", "fnnasclub": "FnNasClub", "v2ex": "V2ex", "smzdm": "SMZDM", "youdao": "YouDao"}


def checkin(key):
    cookie = required("cookie", "服务登录 Cookie")
    module = importlib.import_module(f"dailycheckin.{key}.main")
    cls = getattr(module, CLASSES[key])
    service = cls({"cookie": cookie})
    if key == "tieba":
        request_once = service.request
        service.request = lambda url, method="get", data=None, retry=1: request_once(url, method, data, retry=1)
    original = requests.sessions.Session.request

    def secured(session, method, url, **kwargs):
        # 旧版源码使用 HTTP 或关闭证书验证；适配时统一恢复 HTTPS 与 TLS 校验。
        if url.startswith("http://"):
            url = "https://" + url[7:]
        if not url.startswith("https://"):
            raise CheckinError("上游引用了非 HTTPS 签到接口，未发送凭据")
        kwargs["verify"] = True
        kwargs["allow_redirects"] = False
        kwargs.setdefault("timeout", (10, 20))
        response = original(session, method, url, **kwargs)
        # V2EX 的领取完成可以返回跳转；不跟随跳转，随后直接读取固定的奖励页确认。
        if key == "v2ex" and url.startswith("https://www.v2ex.com/mission/daily/redeem?once=") and response.status_code in (301, 302, 303, 307, 308):
            return response
        if not 200 <= response.status_code < 300:
            raise CheckinError(f"签到接口返回 HTTP {response.status_code}，请检查网页登录状态")
        return response

    with patch.object(requests.sessions.Session, "request", secured):
        if key == "baiduwp":
            payload = Api("https://pan.baidu.com", {"Cookie": cookie, "Referer": "https://pan.baidu.com/wap/svip/growth/task"}).request("GET", "/rest/2.0/membership/level?app_id=250528&web=5&method=signin")
            if any(number(payload[key]) != 0 for key in ("errno", "error_code") if key in payload):
                return failed("百度网盘签到被拒绝，请检查 Cookie 与官方签到页")
            count = number(payload.get("points"))
            return completed(f"百度网盘签到获得 {count:g} 成长值") if count is not None and count > 0 else failed("百度网盘未返回正签到成长值，请到官方签到页核对")
        if key == "youdao":
            response = requests.post("https://note.youdao.com/yws/mapi/user?method=checkin", headers={"Cookie": cookie})
            data = response.json()
            space = number(data.get("space"))
            return completed(f"有道云笔记签到获得 {space / 1048576:g} MB") if space is not None and space > 0 else failed("有道云笔记未确认新增空间，请检查官方签到页与登录状态")
        if key == "smzdm":
            headers = {"Cookie": cookie, "User-Agent": "smzdm_android_V10.4.1 rv:841 (Android12;zh)smzdmapp"}
            token = service.robot_token(headers)
            message, _ = service.sign(headers, token)
        elif key == "v2ex":
            session = requests.Session()
            session.headers.update({"Cookie": cookie, "Referer": "https://www.v2ex.com/mission/daily"})
            before = session.get("https://www.v2ex.com/mission/daily").text
            if "每日登录奖励已领取" in before:
                return completed("V2EX 今日已领取登录奖励", already=True)
            match = re.search(r"/mission/daily/redeem\?once=\d+", before)
            if not match:
                return failed("V2EX 未找到每日奖励入口，请在官方网页检查登录或验证码")
            session.get("https://www.v2ex.com" + match.group(0))
            after = session.get("https://www.v2ex.com/mission/daily").text
            return completed("V2EX 每日登录奖励已领取") if "每日登录奖励已领取" in after else failed("V2EX 已提交领取，但页面未确认完成，请在官方网页核对")
        elif key in ("enshan", "fnnasclub"):
            session = requests.Session()
            session.headers.update({"Cookie": cookie, "Referer": "https://www.right.com.cn/forum/" if key == "enshan" else "https://club.fnnas.com/"})
            if key == "enshan":
                messages = service.sign(session, service.get_formhash_from_page(session))
            else:
                messages = service.sign(session, service.get_sign_param_from_page(session))
            message = "\n".join(f"{row.get('name', '')}: {row.get('value', '')}" for row in messages)
        else:
            message = service.main()
    message = str(message or "")
    checked_message = re.sub(r"签到失败\s*[:：]\s*0(?=\D|$)", "", message) if key == "tieba" else message
    if re.search(r"过期|失效|未登录|未登陆|未能|未完成|失败|错误|异常|error|failed", checked_message, re.I):
        return failed("签到尚未确认，请检查登录态与上游输出：\n" + message)
    if key == "tieba":
        counts = re.findall(r"(?:签到成功|已经签到)\s*[:：]\s*(\d+)", message)
        ok = bool(counts) and sum(map(int, counts)) > 0
    else:
        ok = bool(re.search(r"签到成功|打卡成功|已签到|已经签到|已成功签到|已经领取", message))
    return completed(message) if ok else failed("脚本已运行，但没有明确签到完成凭据：\n" + message)
