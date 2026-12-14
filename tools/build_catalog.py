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

    def add(id, name, description, call, fields, login=None, source="Agent2Providers", service=None, category="日常签到", verification="offline-tested-live-unverified"):
        entry = {"id": id, "name": name, "description": description + "；已适配，真实账号待验证。", "engine": "PYTHON", "path": f"scripts/{id}.py", "serviceId": service or id, "fields": fields, "source": source, "verification": verification, "category": category}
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
    add("bilibili-daily", "哔哩哔哩每日登录奖励", "每天登录领取经验与硬币；先取匿名 Cookie 规避风控 412", ("checkins.bilibili", "daily()"),
        [field("cookie", "本机签到凭据 · 登录 Cookie")], cookie_login("https://www.bilibili.com/", ["SESSDATA", "bili_jct"]),
        source="Sitoi/dailycheckin", category="影音与内容")
    add("alipan", "阿里云盘", "核对签到天数与当日记录；访问令牌过期后需重新登录", ("checkins.alipan", "checkin()"), [field("access_token", "本机签到凭据 · access_token")], {"url": "https://www.alipan.com/drive/", "cookieUrl": "https://www.alipan.com/", "storageKey": "token", "storageField": "access_token", "credentialField": "access_token"}, source="Sitoi/dailycheckin")
    for id, title, international in (("modelscope", "魔搭 ModelScope 国内站", False), ("modelscope-intl", "魔搭 ModelScope 国际站", True)):
        add(id, title, "通过当日 daily_active 发放流水确认魔粒到账；两站登录态分开", ("checkins.ai_platforms", f"modelscope({international})"), [field("token", "本机签到凭据 · ms- 访问令牌（或填 Cookie）", required=False), field("cookie", "本机签到凭据 · 网页 Cookie（或填访问令牌）", required=False)], cookie_login("https://www.modelscope.ai/" if international else "https://modelscope.cn/", ["m_session_id"]))
    add("workbuddy", "WorkBuddy 国内版", "领取每日签到积分；手动填写官方会话，国际版无此签到接口", ("checkins.ai_platforms", "workbuddy()"), [field("access_token", "本机签到凭据 · accessToken"), field("uid", "用户 ID", secret=False), field("domain", "会话 domain（选填）", secret=False, required=False), field("enterprise_id", "企业 ID（选填）", secret=False, required=False), field("department", "部门（选填）", secret=False, required=False), field("endpoint", "官方国内端点", secret=False, default="https://www.workbuddy.cn")])
    add("loomy", "Loomy 每日积分", "使用已有 session 刷新每日赠送积分；返回业务码 000000 才确认", ("checkins.ai_platforms", "loomy()"), [field("session", "本机签到凭据 · Loomy session")])
    add("astudio", "讯飞 AStudio", "读取积分后触发每日登录，再核对通用与星火积分；零增加不报成功", ("checkins.ai_platforms", "astudio()"), [field("cookie", "本机签到凭据 · Cookie（含 token、account_id）"), field("studio_version", "客户端版本", secret=False, default="3.5.1")], cookie_login("https://agent.xfyun.cn/", ["token", "account_id"]))
    add("lobsterai", "有道龙虾 LobsterAI", "检查活动与当日状态，领取后回查；使用按账号和日期固定的幂等键", ("checkins.ai_platforms", "lobsterai()"), [field("access_token", "本机签到凭据 · accessToken"), field("client_version", "官方客户端版本", secret=False, default="2026.9.4")])
    add("raccoon", "小浣熊每日积分", "触发每日发放，核对 daily_grant 正积分账单", ("checkins.raccoon", "checkin()"), [field("access_token", "本机签到凭据 · 访问令牌"), field("org_code", "组织代码（个人账号留空）", secret=False, required=False), field("client_version", "客户端版本", secret=False, default="v1.1.5")])
    add("newapi", "New API 站点通用签到", "填写自己的 HTTPS 站点与用户 ID；签到前后读取状态；需要验证码时在官方网页处理", ("checkins.newapi", "checkin()"), [field("base_url", "站点地址（HTTPS）", secret=False), field("user_id", "站点用户 ID", secret=False), field("cookie", "本机签到凭据 · 登录 Cookie（或填账号令牌）", required=False), field("access_token", "本机签到凭据 · 账号令牌（非模型 API Key）", required=False)], source="qixing-jk/all-api-hub; QuantumNous/new-api")

    # 米游社国服：一个入口签全部已开启游戏，games 字段可按名称/键筛选
    add(
        "miyoushe", "米游社游戏签到（国服）",
        "原神、星穹铁道、绝区零、崩坏3、未定事件簿、崩坏学园2、星布谷地；每轮先用 stoken 续期 cookie_token_v2，再逐角色签到",
        ("checkins.mihoyo", "checkin(value('games'))"),
        [field("cookie", "本机签到凭据 · 米游社网页 Cookie（需含 ltoken_v2）"),
         field("stoken", "stoken（选填，用于自动续期 48 小时的 cookie_token_v2）", required=False),
         field("games", "签到哪些游戏（逗号分隔，留空=全部）", secret=False, required=False, default="")],
        cookie_login("https://user.miyoushe.com/", ["ltoken_v2"]),
        source="Marchen-orz/MiyoQian", category="游戏签到",
    )
    add(
        "hoyolab", "HoYoLAB 社区签到（国际服）",
        "国际服原神、星穹铁道、绝区零、崩坏3、未定事件簿；只需粘贴 HoYoLAB cookie，不需要设备指纹",
        ("checkins.mihoyo", "hoyolab(value('games'))"),
        [field("cookie", "本机签到凭据 · HoYoLAB Cookie（ltuid_v2 与 ltoken_v2）"),
         field("games", "签到哪些游戏（逗号分隔，留空=全部）", secret=False, required=False, default="")],
        cookie_login("https://www.hoyolab.com/", ["ltuid_v2", "ltoken_v2"]),
        source="Marchen-orz/MiyoQian", category="游戏签到",
    )

    # 来自青龙面板生态的单文件脚本，按 checkins.panel 重写为无 env / 无通知的签到入口
    add("glados", "GLaDOS 机场签到", "机场每日签到领取流量；Cookie 失效会明确提示", ("checkins.panel", "glados()"),
        [field("cookie", "本机签到凭据 · GLaDOS 登录 Cookie")], cookie_login("https://glados.rocks/console", []),
        source="OreosLab/checkinpanel", category="机场与网络")
    add("wps", "WPS 每日签到", "只执行签到；遇到图形验证码时提示手动处理，不做自动打码", ("checkins.panel", "wps()"),
        [field("cookie", "本机签到凭据 · WPS 登录 Cookie")], cookie_login("https://vip.wps.cn/", []),
        source="OreosLab/checkinpanel", category="日常签到")
    add("haidilao", "海底捞会员签到", "用 openId 与 uid 换取令牌后签到，并回查碎片余额", ("checkins.panel", "haidilao()"),
        [field("openid", "本机签到凭据 · openId"), field("uid", "会员 uid", secret=False)],
        source="OreosLab/checkinpanel", category="日常签到")

    # 云盘与社区：端点来自 ql-script-hub / checkinpanel，只保留签到本身
    add("quark", "夸克网盘签到", "每日领取成长空间；已签到会显示连签进度", ("checkins.cloud", "quark()"),
        [field("cookie", "本机签到凭据 · 夸克网盘 Cookie")], cookie_login("https://pan.quark.cn/", []),
        source="agluo/ql-script-hub", category="云盘与存储")
    add("cloud189", "天翼云盘签到", "用手机号与密码登录后签到领取空间；不做抽奖与相册任务", ("checkins.cloud", "cloud189()"),
        [field("username", "本机签到凭据 · 手机号"), field("password", "登录密码")],
        source="OreosLab/checkinpanel", category="云盘与存储")
    add("uc", "UC 网盘签到", "每日领取成长空间；与夸克同属阿里系接口", ("checkins.cloud_extra", "uc()"),
        [field("cookie", "本机签到凭据 · UC 网盘 Cookie")], cookie_login("https://drive.uc.cn/", []),
        source="aliyun-family", category="云盘与存储")
    add("yun139", "中国移动云盘签到", "复制网页请求头的 Authorization 即可签到领云朵；不做上传、互动礼与兑换", ("checkins.cloud_extra", "yun139()"),
        [field("phone", "本机签到凭据 · 手机号"), field("auth", "Authorization（Basic 开头，从 yun.139.com 请求头复制）")],
        source="deeplee/personal-scripts", category="云盘与存储")
    add("nodeseek", "NodeSeek 签到", "领取每日鸡腿；Cookie 失效会明确提示", ("checkins.community", "nodeseek()"),
        [field("cookie", "本机签到凭据 · NodeSeek Cookie")], cookie_login("https://www.nodeseek.com/", []),
        source="agluo/ql-script-hub", category="论坛与社区")
    add("csdn", "CSDN 签到", "只执行签到，不参与抽奖", ("checkins.community", "csdn()"),
        [field("cookie", "本机签到凭据 · CSDN Cookie")], cookie_login("https://www.csdn.net/", []),
        source="OreosLab/checkinpanel", category="论坛与社区")
    add("juejin", "掘金签到", "领取每日矿石；只签到，不抽奖", ("checkins.community", "juejin()"),
        [field("cookie", "本机签到凭据 · 掘金 Cookie")], cookie_login("https://juejin.cn/", []),
        source="OreosLab/checkinpanel", category="论坛与社区")
    add("ikuuu", "ikuuu 机场签到", "邮箱密码登录后领取每日流量", ("checkins.community", "ikuuu()"),
        [field("email", "本机签到凭据 · 登录邮箱"), field("passwd", "登录密码")],
        source="bighammer-link/jichang_dailycheckin", category="机场与网络")

    # 影音类：端点来自 deeplee/personal-scripts，只保留签到
    add("netease", "网易云音乐签到", "每日签到领云贝；weapi 加密在本地完成", ("checkins.media", "netease()"),
        [field("cookie", "本机签到凭据 · 网易云音乐 Cookie")], cookie_login("https://music.163.com/", ["MUSIC_U"]),
        source="deeplee/personal-scripts", category="影音与内容")
    add("tencent-video", "腾讯视频签到", "每日签到领 V力值；需要完整 Cookie（含 vqq_openid）", ("checkins.media", "tencent_video()"),
        [field("cookie", "本机签到凭据 · 腾讯视频 Cookie")], cookie_login("https://film.video.qq.com/", ["vqq_access_token"]),
        source="deeplee/personal-scripts", category="影音与内容")
    add("iqiyi", "爱奇艺签到", "自然月签到与网页积分签到；不抽奖", ("checkins.media", "iqiyi()"),
        [field("cookie", "本机签到凭据 · 爱奇艺 Cookie（含 P00001、P00003）")], cookie_login("https://www.iqiyi.com/", ["P00001"]),
        source="deeplee/personal-scripts", category="影音与内容")
    return {"schemaVersion": 1, "name": "万能签到精选", "entries": entries}, calls


def generated():
    manifest, calls = catalog()
    files = {"onecheckin.json": json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"}
    for id, (module, expression) in calls.items():
        function = expression.split("(")[0]
        # 表达式里用 value('xxx') 读取选填字段时，入口脚本必须同时导入 value
        names = "run, value" if "value(" in expression else "run"
        files[f"scripts/{id}.py"] = f"# SPDX-License-Identifier: AGPL-3.0-only\nfrom checkins.common import {names}\nfrom {module} import {function}\n\nresult = run(lambda: {expression})\n"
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
        includes = [ROOT / path for path in (
            "onecheckin.json", "sources.lock.json", "README.md", "NOTICE.md", "LICENSE",
            "CONTRIBUTING.md", "docs/research.md", "docs/PROVENANCE.md",
        )]
        for folder in ("checkins", "scripts", "dailycheckin", "licenses"):
            includes.extend(path for path in (ROOT / folder).rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.suffix not in (".pyc", ".pyo"))
        args.bundle.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.bundle, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(includes):
                archive.write(path, "wanneng-qiandao/" + path.relative_to(ROOT).as_posix())
    print(f"已校验 {len(files) - 1} 项签到入口")


if __name__ == "__main__":
    main()
