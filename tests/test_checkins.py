# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib
import json
import os
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from checkins import ai_platforms, alipan, bilibili, common, daily, newapi, raccoon
from tools.build_catalog import generated


class FakeResponse:
    def __init__(self, payload, status=200, text=None):
        self.status_code = status
        self.payload = payload
        self.text = text if text is not None else json.dumps(payload, ensure_ascii=False)
        self.content = self.text.encode()

    def json(self):
        if self.payload is None:
            raise ValueError("not json")
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("fixture")


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.network = patch.object(requests.sessions.Session, "request", side_effect=AssertionError("离线测试禁止访问网络"))
        self.network.start()
        self.pause = patch("checkins.ai_platforms.time.sleep")
        self.pause.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.network.stop)
        self.addCleanup(self.pause.stop)

    def scripted(self, action, responses, values):
        with patch.dict(os.environ, values), patch.object(common.Api, "request", side_effect=responses) as calls:
            result = common.run(action)
            return result, calls

    def test_generated_manifest_and_entrypoints_match(self):
        for relative, expected in generated().items():
            self.assertEqual((ROOT / relative).read_text(encoding="utf-8"), expected, relative)
        manifest = json.loads((ROOT / "onecheckin.json").read_text(encoding="utf-8"))
        self.assertEqual(18, len(manifest["entries"]))
        self.assertEqual(18, len({entry["id"] for entry in manifest["entries"]}))
        for entry in manifest["entries"]:
            with self.subTest(entry=entry["id"]):
                result = runpy.run_path(str(ROOT / entry["path"]))["result"]
                self.assertIs(result["success"], False)
                self.assertIn("请填写", result["message"])

    def test_vendored_files_keep_original_hash_and_license(self):
        lock = json.loads((ROOT / "sources.lock.json").read_text(encoding="utf-8"))
        for relative, info in lock["vendoredFiles"].items():
            self.assertEqual(info["sha256"], hashlib.sha256((ROOT / relative).read_bytes()).hexdigest())
        self.assertIn("Copyright (c) 2021 Sitoi", (ROOT / "dailycheckin/LICENSE").read_text())

    def test_number_does_not_treat_booleans_or_nan_as_reward(self):
        for value in (True, False, None, "nan", "inf", {}):
            self.assertIsNone(common.number(value))

    def test_api_rejects_insecure_or_credential_bearing_base(self):
        for base in ("http://example.com", "https://user:pass@example.com", "https://example.com/?token=secret", "https://example.com/#secret"):
            with self.assertRaises(common.CheckinError):
                common.Api(base)

    def test_api_never_follows_redirects_or_prints_response_secrets(self):
        for status in (302, 401, 403, 500):
            with self.subTest(status=status), patch.object(requests.sessions.Session, "request", return_value=FakeResponse({"secret": "fixture-token"}, status)) as request:
                result = common.run(lambda: common.Api("https://example.com").request("POST", "/checkin", json={}))
                self.assertFalse(result["success"])
                self.assertNotIn("fixture-token", result["message"])
                self.assertIs(request.call_args.kwargs["allow_redirects"], False)

    def test_api_rejects_non_json_and_missing_business_result(self):
        for payload in (None, [], "ok"):
            with patch.object(requests.sessions.Session, "request", return_value=FakeResponse(payload)):
                self.assertFalse(common.run(lambda: common.Api("https://example.com").request("GET", "/checkin"))["success"])

    def test_network_uncertainty_never_retries_claim(self):
        with patch.dict(os.environ, {"session": "fixture"}), patch.object(requests.sessions.Session, "request", side_effect=requests.Timeout) as request:
            result = common.run(ai_platforms.loomy)
            self.assertFalse(result["success"])
            self.assertEqual(1, request.call_count)
            self.assertIn("可能已提交", result["message"])

    def test_workbuddy_requires_real_business_evidence(self):
        env = {"access_token": "fixture", "uid": "123"}
        for payload, expected in (({"code": 0, "data": {}}, False), ({"code": 0, "data": {"checked_in": True}}, True), ({"code": 0, "data": {"points": 8}}, True), ({"code": False, "data": {"points": 8}}, False), ({"code": 0, "data": {"points": 0}}, False), ({"code": 401, "message": "未能确认已签到"}, False), ({"code": 100, "message": "今天已签到，请明天再来"}, True)):
            with self.subTest(payload=payload):
                result, calls = self.scripted(ai_platforms.workbuddy, [payload], env)
                self.assertEqual(expected, result["success"])
                self.assertEqual(1, calls.call_count)

    def test_workbuddy_rejects_unknown_endpoint_before_sending_token(self):
        result, calls = self.scripted(ai_platforms.workbuddy, [], {"access_token": "fixture", "uid": "123", "endpoint": "https://example.com"})
        self.assertFalse(result["success"])
        calls.assert_not_called()

    def test_modelscope_requires_today_daily_active_earn(self):
        day = ai_platforms.beijing_day()
        base = {"gmt_created": day + " 09:00:00", "type": "EARN", "rule_key": "daily_active", "total_amount": "20"}
        for changes, expected in (({}, True), ({"rule_key": "aliyun_bindlogin"}, False), ({"type": "CONSUME"}, False), ({"gmt_created": "2000-01-01 09:00:00"}, False), ({"total_amount": "nan"}, False), ({"total_amount": 0}, False)):
            row = dict(base, **changes)
            responses = [{"Success": True, "Data": {"records": [row]}}]
            if not expected:
                responses += [{"Success": True, "Data": {}}] + [{"Success": True, "Data": {"records": [row]}}] * 3
            result, _ = self.scripted(ai_platforms.modelscope, responses, {"token": "ms-fixture"})
            self.assertEqual(expected, result["success"], changes)

    def test_modelscope_login_success_without_ledger_is_not_success(self):
        result, calls = self.scripted(ai_platforms.modelscope, [{"Data": {"records": []}}, {"Data": {"id": "fixture"}}] + [{"Data": {"records": []}}] * 3, {"token": "fixture"})
        self.assertFalse(result["success"])
        self.assertEqual(1, sum(call.args[1].endswith("/login/info") for call in calls.call_args_list))

    def test_modelscope_invalid_or_incomplete_ledger_blocks_trigger(self):
        for records in ([{"type": "EARN"}], [{"gmt_created": ai_platforms.beijing_day(), "type": "EARN", "rule_key": "other", "total_amount": 1}] * 50):
            result, calls = self.scripted(ai_platforms.modelscope, [{"Data": {"records": records}}] * 10, {"token": "fixture"})
            self.assertFalse(result["success"])
            self.assertFalse(any(call.args[1].endswith("/login/info") for call in calls.call_args_list))

    def test_modelscope_regions_are_separate(self):
        for international, expected in ((False, "https://modelscope.cn"), (True, "https://www.modelscope.ai")):
            with patch.dict(os.environ, {"token": "fixture"}), patch.object(common.Api, "request", return_value={"Data": {"records": []}}), patch.object(ai_platforms, "Api", wraps=common.Api) as constructor:
                common.run(lambda: ai_platforms.modelscope(international))
                self.assertEqual(expected, constructor.call_args.args[0])

    def test_loomy_business_code_is_required(self):
        for payload, expected in (({"code": "000000", "data": {}}, True), ({"code": "020002"}, False), ({"data": {}}, False), ({"code": 0}, False)):
            result, _ = self.scripted(ai_platforms.loomy, [payload], {"session": "fixture"})
            self.assertEqual(expected, result["success"])

    def test_astudio_needs_positive_observed_reward(self):
        for after, expected in (({"totalBalance": 10}, False), ({"totalBalance": 0}, False), ({"totalBalance": 15}, True), ({"totalBalance": 10, "sparkTotalBalance": 8}, True)):
            responses = [{"flag": True, "code": 0, "data": data} for data in ({"dailyLoginEnabled": True}, {"totalBalance": 10, "sparkTotalBalance": 5}, {"banned": False}, after)]
            result, _ = self.scripted(ai_platforms.astudio, responses, {"cookie": "token=fixture; account_id=1"})
            self.assertEqual(expected, result["success"])

    def test_astudio_unknown_activity_blocks_mutation(self):
        result, calls = self.scripted(ai_platforms.astudio, [{"flag": True, "code": 0, "data": {}}], {"cookie": "fixture"})
        self.assertFalse(result["success"])
        self.assertEqual(1, calls.call_count)

    def lobster_responses(self, done=False):
        values = [{"slotState": "available", "activity": {"activityCode": "daily", "configRevision": 2}}, {"state": {"claimedToday": False}, "actions": ["check_in"]}, {"result": {"credits": 5}}, {"state": {"claimedToday": done}}]
        return [{"code": 0, "data": data} for data in values]

    def test_lobsterai_requires_confirming_readback(self):
        for done in (False, True):
            result, calls = self.scripted(ai_platforms.lobsterai, self.lobster_responses(done), {"access_token": "fixture"})
            self.assertIs(result["success"], done)
            self.assertEqual(1, sum(call.args[0] == "POST" for call in calls.call_args_list))

    def test_lobsterai_idempotency_key_survives_repeated_runs(self):
        keys = []
        for _ in range(2):
            _, calls = self.scripted(ai_platforms.lobsterai, self.lobster_responses(True), {"access_token": "fixture"})
            keys.append(calls.call_args_list[2].kwargs["json"]["idempotencyKey"])
        self.assertEqual(keys[0], keys[1])
        self.assertNotIn("fixture", keys[0])

    def test_lobsterai_already_or_missing_permission_never_claims(self):
        for context, success in (({"state": {"claimedToday": True}}, True), ({"state": {"claimedToday": False}, "actions": []}, False), ({"actions": ["check_in"]}, False)):
            replies = self.lobster_responses()[:1] + [{"code": 0, "data": context}]
            result, calls = self.scripted(ai_platforms.lobsterai, replies, {"access_token": "fixture"})
            self.assertEqual(success, result["success"])
            self.assertFalse(any(call.args[0] == "POST" for call in calls.call_args_list))

    def test_newapi_checks_before_and_after(self):
        for done in (False, True):
            replies = [{"success": True, "data": {"enabled": True, "stats": {"checked_in_today": False}}}, {"success": True}, {"success": True, "data": {"enabled": True, "stats": {"checked_in_today": done}}}]
            result, calls = self.scripted(newapi.checkin, replies, {"base_url": "https://example.com", "user_id": "1", "cookie": "fixture"})
            self.assertIs(result["success"], done)
            self.assertEqual(1, sum(call.args[0] == "POST" for call in calls.call_args_list))

    def test_newapi_already_or_unknown_status_never_claims(self):
        for stats, expected in (({"checked_in_today": True}, True), ({}, False), ({"checked_in_today": "false"}, False)):
            result, calls = self.scripted(newapi.checkin, [{"success": True, "data": {"enabled": True, "stats": stats}}], {"base_url": "https://example.com", "user_id": "1", "access_token": "fixture"})
            self.assertEqual(expected, result["success"])
            self.assertEqual(1, calls.call_count)

    def test_newapi_captcha_rejection_is_not_replayed(self):
        result, calls = self.scripted(newapi.checkin, [{"success": True, "data": {"enabled": True, "stats": {"checked_in_today": False}}}, {"success": False, "message": "captcha"}], {"base_url": "https://example.com", "user_id": "1", "cookie": "fixture"})
        self.assertFalse(result["success"])
        self.assertEqual(2, calls.call_count)

    def test_raccoon_requires_daily_grant_on_beijing_day(self):
        day = ai_platforms.beijing_day()
        for kind, expected in (("daily_grant", True), ("monthly_grant", False)):
            row = {"biz_type": kind, "points": 5, "grant_at": day + "T09:00:00+08:00"}
            page = {"code": 0, "data": {"items": [row], "has_more": False}}
            result, calls = self.scripted(raccoon.checkin, [page] if expected else [page, {"code": 0, "data": {}}, page], {"access_token": "fixture"})
            self.assertEqual(expected, result["success"])

    def test_alipan_false_success_and_missing_day_are_rejected(self):
        for payload, expected in (({"success": False, "result": {}}, False), ({"success": True, "result": {"signInCount": 3, "signInLogs": [{"day": 3, "status": "normal"}]}}, True), ({"success": True, "result": {"signInCount": 3, "signInLogs": [{"day": 2, "status": "normal"}]}}, False)):
            result, calls = self.scripted(alipan.checkin, [payload], {"access_token": "fixture"})
            self.assertEqual(expected, result["success"])
            self.assertEqual(1, calls.call_count)

    def test_bilibili_live_and_manga_use_explicit_business_codes(self):
        for action, payload, expected in ((bilibili.live, {"code": 1011040}, True), (bilibili.live, {"code": 0, "data": {}}, False), (bilibili.live, {"code": 0, "data": {"hadSignDays": 1}}, True), (bilibili.manga, {"code": -1}, False), (bilibili.manga, {"code": 0}, True), (bilibili.manga, {"code": 1, "msg": "clockin clockin is duplicate"}, True)):
            result, _ = self.scripted(action, [payload], {"cookie": "fixture"})
            self.assertEqual(expected, result["success"])

    def test_v2ex_uses_same_day_confirmation_not_historical_balance(self):
        for after, expected in (("每日登录奖励已领取", True), ("历史余额 999", False)):
            with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(requests.sessions.Session, "request", side_effect=[FakeResponse({}, text="/mission/daily/redeem?once=123"), FakeResponse({}, status=302), FakeResponse({}, text=after)]) as calls:
                result = common.run(lambda: daily.checkin("v2ex"))
                self.assertEqual(expected, result["success"])
                self.assertEqual(3, calls.call_count)
                self.assertTrue(all(call.kwargs["verify"] for call in calls.call_args_list))
                self.assertTrue(all(call.kwargs["allow_redirects"] is False for call in calls.call_args_list))

    def test_baidu_only_signs_and_does_not_answer_questions(self):
        with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(requests.sessions.Session, "request", return_value=FakeResponse({"points": 2})) as calls:
            result = common.run(lambda: daily.checkin("baiduwp"))
            self.assertTrue(result["success"])
            self.assertEqual(1, calls.call_count)
            self.assertIn("method=signin", str(calls.call_args))

    def test_tieba_zero_failures_not_confused_with_failed_result(self):
        cls = importlib.import_module("dailycheckin.tieba.main").Tieba
        for message, expected in (("签到成功: 2\n签到失败: 0", True), ("签到成功: 2\n签到失败: 1", False), ("签到成功: 0\n已经签到: 0\n签到失败: 0", False), ("签到成功: 1\nCookie 已过期\n签到失败: 0", False)):
            with patch.dict(os.environ, {"cookie": "BDUSS=fixture"}), patch.object(cls, "main", return_value=message):
                self.assertEqual(expected, common.run(lambda: daily.checkin("tieba"))["success"])

    def test_enshan_calls_only_sign_endpoint(self):
        replies = [FakeResponse({}, text='<input name="formhash" value="abc123">'), FakeResponse({"success": True, "message": "签到成功", "continuous_days": 2})]
        with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(requests.sessions.Session, "request", side_effect=replies) as calls:
            result = common.run(lambda: daily.checkin("enshan"))
            self.assertTrue(result["success"])
            self.assertEqual(2, calls.call_count)

    def test_fnnas_recognizes_success_duplicate_and_unknown_page(self):
        for text, expected in (("恭喜您，打卡成功！", True), ("您今天已经打过卡了，请勿重复操作！", True), ("请先登录", False)):
            replies = [FakeResponse({}, text='<a href="plugin.php?id=zqlj_sign&sign=abc123" class="btna">点击打卡</a>'), FakeResponse({}, text=text)]
            with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(requests.sessions.Session, "request", side_effect=replies) as calls:
                self.assertEqual(expected, common.run(lambda: daily.checkin("fnnasclub"))["success"])
                self.assertEqual(2, calls.call_count)

    def test_smzdm_does_not_run_lottery(self):
        cls = importlib.import_module("dailycheckin.smzdm.main").SMZDM
        with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(cls, "active", side_effect=AssertionError("不执行抽奖")), patch.object(requests.sessions.Session, "request", side_effect=[FakeResponse({"data": {"token": "fixture"}}), FakeResponse({"error_msg": "签到成功"})]) as calls:
            self.assertTrue(common.run(lambda: daily.checkin("smzdm"))["success"])
            self.assertEqual(2, calls.call_count)

    def test_youdao_only_calls_checkin_and_needs_space_reward(self):
        for space, expected in ((1048576, True), (0, False), (None, False)):
            with patch.dict(os.environ, {"cookie": "fixture"}), patch.object(requests.sessions.Session, "request", return_value=FakeResponse({"space": space})) as calls:
                self.assertEqual(expected, common.run(lambda: daily.checkin("youdao"))["success"])
                self.assertEqual(1, calls.call_count)
                self.assertIn("method=checkin", str(calls.call_args))

    def test_legacy_tieba_write_is_never_automatically_replayed(self):
        cls = importlib.import_module("dailycheckin.tieba.main").Tieba
        seen = []
        def fake_main(instance):
            seen.append(instance.request("https://tieba.baidu.com/fixture", "post", {}))
            return "签到成功: 1\n签到失败: 0"
        with patch.dict(os.environ, {"cookie": "BDUSS=fixture"}), patch.object(cls, "main", fake_main), patch.object(requests.sessions.Session, "request", side_effect=requests.Timeout) as calls:
            with self.assertRaises(Exception):
                daily.checkin("tieba")
            self.assertEqual(1, calls.call_count)


if __name__ == "__main__":
    unittest.main()
