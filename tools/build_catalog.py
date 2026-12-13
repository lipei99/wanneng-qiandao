# SPDX-License-Identifier: AGPL-3.0-only
"""生成 OneCheckin v1 清单与固定入口，不访问网络、不执行签到。"""
import argparse
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def field(key, label, secret=True, required=True, default=""):
    return {"key": key, "label": label, "secret": secret, "required": required, "defaultValue": default}


def cookie_login(url, cookies=()):
    return {"url": url, "cookieUrl": url, "requiredCookies": list(cookies), "credentialField": "cookie"}


def catalog():
    entries = []
    calls = {}

    def add(id, name, description, call, fields, login=None, source="Agent2Providers", service=None):
        entry = {"id": id, "name": name, "description": description + "；已适配，真实账号待验证。", "engine": "PYTHON", "path": f"scripts/{id}.py", "serviceId": service or id, "fields": fields, "source": source, "verification": "offline-tested-live-unverified", "category": "日常签到"}
        if login:
            entry["login"] = login
        entries.append(entry)
        calls[id] = call

    daily = [
        ("tieba", "百度贴吧", "为已关注的贴吧签到；部分贴吧可能要求人工验证", "https://tieba.baidu.com/", ["BDUSS"]),
        ("baiduwp", "百度网盘", "仅会员成长值签到", "https://pan.baidu.com/", ["BDUSS"]),
        ("enshan", "恩山无线论坛", "每日签到", "https://www.right.com.cn/forum/", []),
        ("fnnasclub", "飞牛社区", "每日打卡", "https://club.fnnas.com/", []),
        ("v2ex", "V2EX", "领取每日登录奖励", "https://www.v2ex.com/signin", ["A2"]),
        ("smzdm", "什么值得买", "只执行签到，不参与抽奖", "https://www.smzdm.com/", ["__ckguid"]),
        ("youdao", "有道云笔记", "只调用签到接口领取空间", "https://note.youdao.com/web/", ["YNOTE_SESS"]),
    ]
    for id, name, desc, url, cookies in daily:
        add(id, name, desc, ("checkins.daily", f"checkin('{id}')"), [field("cookie", "本机签到凭据 · 登录 Cookie")], cookie_login(url, cookies), source="Sitoi/dailycheckin", service="dailycheckin:" + id)
    for id, title, method in (("bilibili-live", "哔哩哔哩直播", "live()"), ("bilibili-manga", "哔哩哔哩漫画", "manga()")):
        add(id, title, "单独的每日签到入口", ("checkins.bilibili", method), [field("cookie", "本机签到凭据 · 登录 Cookie")], cookie_login("https://www.bilibili.com/", ["SESSDATA", "bili_jct"]), source="Sitoi/dailycheckin", service="dailycheckin:bilibili")
    add("alipan", "阿里云盘", "核对签到天数与当日记录；访问令牌过期后需重新登录", ("checkins.alipan", "checkin()"), [field("access_token", "本机签到凭据 · access_token")], {"url": "https://www.alipan.com/drive/", "cookieUrl": "https://www.alipan.com/", "storageKey": "token", "storageField": "access_token", "credentialField": "access_token"}, source="Sitoi/dailycheckin")
    for id, title, international in (("modelscope", "魔搭 ModelScope 国内站", False), ("modelscope-intl", "魔搭 ModelScope 国际站", True)):
        add(id, title, "通过当日 daily_active 发放流水确认魔粒到账；两站登录态分开", ("checkins.ai_platforms", f"modelscope({international})"), [field("token", "本机签到凭据 · ms- 访问令牌（或填 Cookie）", required=False), field("cookie", "本机签到凭据 · 网页 Cookie（或填访问令牌）", required=False)], cookie_login("https://www.modelscope.ai/" if international else "https://modelscope.cn/", ["m_session_id"]))
    add("workbuddy", "WorkBuddy 国内版", "领取每日签到积分；手动填写官方会话，国际版无此签到接口", ("checkins.ai_platforms", "workbuddy()"), [field("access_token", "本机签到凭据 · accessToken"), field("uid", "用户 ID", secret=False), field("domain", "会话 domain（选填）", secret=False, required=False), field("enterprise_id", "企业 ID（选填）", secret=False, required=False), field("department", "部门（选填）", secret=False, required=False), field("endpoint", "官方国内端点", secret=False, default="https://www.workbuddy.cn")])
    add("loomy", "Loomy 每日积分", "使用已有 session 刷新每日赠送积分；返回业务码 000000 才确认", ("checkins.ai_platforms", "loomy()"), [field("session", "本机签到凭据 · Loomy session")])
    add("astudio", "讯飞 AStudio", "读取积分后触发每日登录，再核对通用与星火积分；零增加不报成功", ("checkins.ai_platforms", "astudio()"), [field("cookie", "本机签到凭据 · Cookie（含 token、account_id）"), field("studio_version", "客户端版本", secret=False, default="3.5.1")], cookie_login("https://agent.xfyun.cn/", ["token", "account_id"]))
    add("lobsterai", "有道龙虾 LobsterAI", "检查活动与当日状态，领取后回查；使用按账号和日期固定的幂等键", ("checkins.ai_platforms", "lobsterai()"), [field("access_token", "本机签到凭据 · accessToken"), field("client_version", "官方客户端版本", secret=False, default="2026.9.4")])
    add("raccoon", "小浣熊每日积分", "触发每日发放，核对 daily_grant 正积分账单", ("checkins.raccoon", "checkin()"), [field("access_token", "本机签到凭据 · 访问令牌"), field("org_code", "组织代码（个人账号留空）", secret=False, required=False), field("client_version", "客户端版本", secret=False, default="v1.1.5")])
    add("newapi", "New API 站点通用签到", "填写自己的 HTTPS 站点与用户 ID；签到前后读取状态；需要验证码时在官方网页处理", ("checkins.newapi", "checkin()"), [field("base_url", "站点地址（HTTPS）", secret=False), field("user_id", "站点用户 ID", secret=False), field("cookie", "本机签到凭据 · 登录 Cookie（或填账号令牌）", required=False), field("access_token", "本机签到凭据 · 账号令牌（非模型 API Key）", required=False)], source="qixing-jk/all-api-hub; QuantumNous/new-api")
    return {"schemaVersion": 1, "name": "万能签到精选", "entries": entries}, calls


def generated():
    manifest, calls = catalog()
    files = {"onecheckin.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"}
    for id, (module, expression) in calls.items():
        function = expression.split("(")[0]
        files[f"scripts/{id}.py"] = f"# SPDX-License-Identifier: AGPL-3.0-only\nfrom checkins.common import run\nfrom {module} import {function}\n\nresult = run(lambda: {expression})\n"
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    files = generated()
    for path, content in files.items():
        target = ROOT / path
        if args.check:
            if not target.is_file() or target.read_text(encoding="utf-8") != content:
                raise SystemExit(f"生成内容未同步：{path}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
    if args.bundle:
        includes = [ROOT / path for path in ("onecheckin.json", "sources.lock.json", "README.md", "NOTICE.md", "LICENSE", "docs/research.md")]
        for folder in ("checkins", "scripts", "dailycheckin", "licenses"):
            includes.extend(path for path in (ROOT / folder).rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo"))
        args.bundle.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.bundle, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(includes):
                archive.write(path, "wanneng-qiandao/" + path.relative_to(ROOT).as_posix())
    print(f"已校验 {len(files) - 1} 项签到入口")


if __name__ == "__main__":
    main()
