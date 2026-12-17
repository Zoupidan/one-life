"""离线测试：python -m unittest discover -s tests -v（不联网、不花单位）。"""

import json
import os
import tempfile
import unittest
from pathlib import Path

import onein8b as o

STATE = {"name": "万宇", "sex": "M", "age": 7, "year": 2007, "place": "town", "education": "none", "health": 80}


def reply(**kw):
    base = {"meta": {"engine": "0.12.3", "simulated": "simulated lives"}, "state": dict(STATE),
            "events": [[7, "你掉了一颗牙。", "某事实"]], "met": [], "ended": False,
            "usage": {"used": 3, "quota": 2000, "this_call": 1}}
    base.update(kw)
    return base


def live_reply(token="sealed-token", **kw):
    """一份带决定卡 / 重心 / 支出表的未结束应答。"""
    return reply(
        token=token,
        decision={"id": "hobby", "question": "找到喜欢的事", "about": "几件空闲时想试的事",
                  "choices": [{"key": "go", "label": "围棋", "note": "静"}, {"key": "ball", "label": "棒球", "note": None}]},
        focus={"now": None, "options": [{"key": "study", "name": "读书", "does": "知识↑"}]},
        sheet=[{"id": "dinner", "name": "聚餐", "does": "幸福+2", "price_ppp": 150, "can": False, "why": "钱不够"},
               {"id": "bike", "name": "自行车", "does": "幸福+3", "price_ppp": 180, "can": True, "why": None}],
        **kw,
    )


class FakeClient:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def live(self, body, retry=True):
        self.calls.append(body)
        return json.loads(json.dumps(self.replies.pop(0)))


class ValidateTests(unittest.TestCase):
    def test_happy_path_and_local_fields_are_dropped(self):
        p = o.validate(live_reply(), {"choose": "go", "focus": "study", "buy": ["bike"], "say": "内心话", "until": "year"})
        self.assertEqual(p, {"choose": "go", "focus": "study", "buy": ["bike"], "until": "year"})

    def test_rejections_never_charge(self):
        r = live_reply()
        bad = [{"choose": "nope"}, {"choose": "围棋"}, {"focus": "play"}, {"buy": ["dinner"]}, {"buy": ["ghost"]},
               {"until": "soon"}, {"until": True}, {"mood": "happy"}, {"view": True, "choose": "go"}, {"choose": "go"}]
        for action in bad[:-1]:
            with self.assertRaises(o.ActionError, msg=action):
                o.validate(r, action)
        with self.assertRaises(o.ActionError):
            o.validate(reply(decision=None, focus=None, sheet=None), bad[-1])
        with self.assertRaises(o.ActionError):
            o.validate(reply(ended=True, death={"age": 90}), {"choose": "go"})

    def test_strict_types_and_empty_payload(self):
        r = live_reply()
        for action in ({"buy": 1}, {"buy": True}, {"buy": [["bike"]]}, {"buy": [3]}, {"until": "²"}, {"until": 3.5},
                       {"until": 999}, {"until": -2}, {"until": " 50 "}, {"view": False}, {"view": "no"},
                       {"say": "只有内心话"}, {"until": None}, {"buy": []}, {"choose": " "}):
            with self.assertRaises(o.ActionError, msg=action):
                o.validate(r, action)
        with self.assertRaises(o.ActionError) as cm:
            o.validate(live_reply(), {"until": "decision"})
        self.assertIn("请填 choose", str(cm.exception))
        self.assertEqual(o.validate(live_reply(), {"choose": " go ", "until": "Decision"}), {"choose": "go", "until": "decision"})
        self.assertEqual(o.validate(live_reply(), {"choose": "go", "buy": "bike"}), {"choose": "go", "buy": ["bike"]})

    def test_view_and_until_forms(self):
        self.assertEqual(o.validate(live_reply(), {"view": True}), {"view": True})
        self.assertEqual(o.validate(live_reply(), {"view": "true"}), {"view": True})
        self.assertEqual(o.validate(reply(), {"until": "30"}), {"until": 30})
        self.assertEqual(o.validate(reply(), {"until": 30}), {"until": 30})
        self.assertEqual(o.validate(dict(reply(), state={"age": 7}), {"until": 12}), {"until": 12})
        self.assertEqual(o.validate(reply(), {"until": "decision"}), {"until": "decision"})


class ParseTests(unittest.TestCase):
    def test_finds_first_balanced_object(self):
        self.assertEqual(o.parse_action('好的：\n```json\n{"choose":"go","say":"带 } 的字符串"}\n``` 完'), {"choose": "go", "say": "带 } 的字符串"})
        self.assertEqual(o.parse_action('示例 {} 然后 {"until":"year"}'), {"until": "year"})
        with self.assertRaises(o.ActionError):
            o.parse_action("我不想选。")


class RenderTests(unittest.TestCase):
    def test_alive_observation_is_self_contained(self):
        text = o.render(live_reply(), 3)
        for must in ("第 3 步", "进行中", "key=\"go\"", "key=\"study\"", 'id="bike"', "can=是", "can=否", "钱不够", "某事实"):
            self.assertIn(must, text)
        self.assertNotIn("sealed-token", text)

    def test_ended_observation_has_death_and_no_choices(self):
        text = o.render(reply(ended=True, death={"age": 90, "cause": "diar", "where": "CHN"}), 60)
        self.assertIn("已结束", text)
        self.assertIn("腹泻疾病（diar）", text)
        self.assertNotIn("等待你的决定", text)


class SessionTests(unittest.TestCase):
    def test_token_lives_only_in_session_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            c = FakeClient(live_reply(), live_reply(token="t2"), live_reply(token="t3"), reply(ended=True, death={"age": 90, "cause": "diar", "where": "CHN"}))
            s = o.Session.begin(c, path, country="CHN", seed=7, lang=None)
            self.assertEqual(c.calls[0], {"country": "CHN", "seed": 7})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["token"], "sealed-token")
            self.assertNotIn("token", s.last)

            s.step(c, {"choose": "go"})
            self.assertEqual(c.calls[1], {"token": "sealed-token", "choose": "go"})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["token"], "t2")
            self.assertEqual(s.state["step"], 1)

            s.view(c)
            self.assertEqual(c.calls[2], {"token": "t2", "view": True})
            self.assertEqual((s.state["step"], s.state["views"]), (1, 1))

            s.step(c, {"choose": "go", "until": "decision"})
            self.assertTrue(s.ended)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertIsNone(saved["token"])
            self.assertEqual(saved["step"], 2)
            with self.assertRaises(o.ActionError):
                s.step(c, {"until": "decision"})
            self.assertEqual(len(c.calls), 4)

            again = o.Session.load(path)
            self.assertTrue(again.ended)
            self.assertEqual(again.last["death"]["cause"], "diar")


class ClientTests(unittest.TestCase):
    def test_bad_json_becomes_api_error_not_crash(self):
        class FakeResp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"<html>gateway</html>"

        real = o.urllib.request.urlopen
        o.urllib.request.urlopen = lambda *a, **k: FakeResp()
        try:
            with self.assertRaises(o.ApiError) as cm:
                o.Client("k").live({"until": "decision"}, retry=False)
            self.assertEqual((cm.exception.status, cm.exception.code), (0, "bad_json"))
            self.assertIn("原样重试", str(cm.exception))
        finally:
            o.urllib.request.urlopen = real

    def test_token_kept_when_response_omits_it(self):
        s = o.Session(Path("unused.json"))
        s.state["token"] = "old"
        s._apply({"state": {}, "ended": False, "usage": {"used": 1}})
        self.assertEqual(s.state["token"], "old")
        with self.assertRaises(o.ApiError):
            o.Session(Path("unused2.json"))._apply({"state": {}, "ended": False})


class KeyTests(unittest.TestCase):
    def test_precedence_and_comments(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "k"
            f.write_text("# comment\nk8b_file\n", encoding="utf-8")
            old = os.environ.pop("ONEIN8B_API_KEY", None)
            try:
                self.assertEqual(o.load_key(key_file=str(f)), "k8b_file")
                self.assertEqual(o.load_key("k8b_arg", key_file=str(f)), "k8b_arg")
                os.environ["ONEIN8B_API_KEY"] = "k8b_env"
                self.assertEqual(o.load_key(key_file=str(f)), "k8b_env")
            finally:
                os.environ.pop("ONEIN8B_API_KEY", None)
                if old is not None:
                    os.environ["ONEIN8B_API_KEY"] = old


if __name__ == "__main__":
    unittest.main()
