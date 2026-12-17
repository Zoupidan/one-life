"""onein8b — 把 1in8b Engine 的人生模拟变成一场纯文本对局。

三条设计只做三件事：
  1. 模型只见文本观察，只回一个小 JSON 行动；不用视觉、浏览器或截图。
  2. 金钥只在本进程（环境变量或 .key 文件），封存 token 只在 Session 文件；
     两者都不进观察文本、模型上下文或日志。
  3. 行动先对照当前观察在本地校验；不合法就不发送，也不花一个单位。

只用标准库，Python 3.9+。协议见 protocol/1in8b-text-protocol.zh-CN.md。
"""

from __future__ import annotations

import http.client
import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://1in8b.life"
UA = "onein8b-text/2.0 (+https://1in8b.life)"
ACTION_KEYS = ("choose", "focus", "buy", "until", "view")
LOCAL_KEYS = ("say", "note", "comment", "thought", "message", "reason")  # 只留在本地，不发给引擎
TRUTHY = {"1", "true", "yes", "on"}

CAUSES = {
    "can": "癌症", "cir": "肝硬化（肝病）", "cong": "先天性异常", "copd": "慢性阻塞性肺病", "dem": "失智症",
    "dia": "糖尿病并发症", "diar": "腹泻疾病", "drown": "溺水", "fall": "跌倒意外", "fire": "火灾·烧烫伤",
    "hiv": "艾滋病", "hom": "他杀", "ihd": "缺血性心脏病（心肌梗塞）", "inj": "意外事故", "kid": "慢性肾脏病",
    "lri": "肺炎（下呼吸道感染）", "mal": "疟疾", "mat": "分娩并发症", "neo": "新生儿疾病", "nut": "营养不良",
    "ocd": "其他疾病", "od": "药物过量", "oinf": "传染病", "road": "交通事故", "str": "脑中风",
    "suic": "自杀", "tb": "结核病", "war": "武装冲突",
}
MET = {"earthquake": "地震", "economic_crisis": "经济危机", "pandemic": "大流行", "flood": "洪水",
       "heatwave": "热浪", "drought": "干旱", "storm": "风暴", "war": "战争", "famine": "饥荒",
       "war_in_birth_country": "母国战争", "war_ended": "战争结束", "mass_violence": "大规模暴力", "independence": "独立",
       "tsunami": "海啸", "power_cuts": "停电", "factory_jobs": "工厂就业变化", "price_rise": "物价上涨",
       "price_fall": "物价下跌", "electricity": "家里通电", "home_tv": "第一台电视", "home_phone": "第一台电话",
       "home_computer": "第一台电脑", "mobile_phone": "第一部手机"}
SEX = {"M": "男", "F": "女"}
PLACE = {"town": "城镇", "village": "乡村"}
EDU = {"none": "未上学（none）", "primary": "小学（primary）", "lower_secondary": "初中（lower_secondary）",
       "upper_secondary": "高中（upper_secondary）", "university": "大学（university）", "graduate": "研究生（graduate）"}


class ApiError(Exception):
    """引擎答错或网络失败（status=0）。"""

    def __init__(self, status: int, code: str, message: str, payload: dict | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.payload = status, code, message, payload or {}

    def __str__(self) -> str:
        extra = "".join(f" ({k}: {self.payload[k]})" for k in ("resets", "more") if self.payload.get(k))
        return f"[{self.status} {self.code}] {self.message}{extra}"


class ActionError(Exception):
    """行动与当前观察不符：本地拒绝，未发送、未扣单位。"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_key(key: str | None = None, key_file: str | None = None) -> str:
    """找金钥：参数 > 环境变量 ONEIN8B_API_KEY > 显式 key 文件（必须存在）> 仓库根 .key。绝不打印。"""
    if key and key.strip():
        return key.strip()
    env = (os.environ.get("ONEIN8B_API_KEY") or "").strip()
    if env:
        return env
    if key_file:
        paths = [Path(key_file).expanduser()]
    else:
        paths = [Path(__file__).with_name(".key"), Path.home() / ".config" / "onein8b" / "key"]
    for p in paths:
        try:
            if p.is_file():
                for line in p.read_text(encoding="utf-8").splitlines():
                    if line.strip() and not line.startswith("#"):
                        return line.strip()
        except OSError as e:
            if key_file:
                raise SystemExit(f"金钥文件读不了：{p}（{e}）") from None
    if key_file:
        raise SystemExit(f"金钥文件不存在：{paths[0]}")
    raise SystemExit("未找到金钥。先运行 `python getkey.py` 自动申领一把（几秒完成，写入仓库根 .key）；"
                     "也可以自己用任意邮箱给 api@1in8b.life 发一封任意内容的邮件，把回信里的 k8b_… 写进 .key。")


# --------------------------------------------------------------------------- 行动：解析与本地校验

def parse_action(text: str) -> dict:
    """从模型回复里取出 JSON 对象：优先含 choose/focus/buy/until/view 的那个，其次第一个非空对象。"""
    objects: list[dict] = []
    i = text.find("{")
    while i != -1:
        depth, in_str, esc, end = 0, False, False, -1
        for j in range(i, len(text)):
            c = text[j]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = j
                    break
        if end != -1:
            try:
                obj = json.loads(text[i:end + 1])
                if isinstance(obj, dict) and obj:
                    objects.append(obj)
            except ValueError:
                pass
        i = text.find("{", i + 1)
    for obj in objects:
        if any(k in obj for k in ACTION_KEYS):
            return obj
    if objects:
        return objects[0]
    raise ActionError('回复里没有找到合法的 JSON 对象（只回一个，如 {"choose":"cur"}）。')


def _options_text(items: list[dict], key: str = "key", name: str = "label") -> str:
    return "；".join(f"{o.get(key)}（{o.get(name) or o.get('name') or ''}）" for o in items)


def validate(resp: dict, action: dict) -> dict:
    """对照当前观察校验行动，返回要发给引擎的字段（不含 token）。不合法抛 ActionError：绝不发送、不扣单位。"""
    if not isinstance(action, dict):
        raise ActionError("行动必须是一个 JSON 对象。")
    if resp.get("ended"):
        raise ActionError("这段人生已经结束，不能再行动。")
    unknown = [k for k in action if k not in ACTION_KEYS + LOCAL_KEYS and not k.startswith("_")]
    if unknown:
        raise ActionError(f"不认识的字段：{', '.join(unknown)}。可用字段：choose, focus, buy, until, view（say/note 只留本地）。")

    if "view" in action:
        v = action["view"]
        ok = v is True or (isinstance(v, str) and v.strip().lower() in TRUTHY) or (isinstance(v, int) and not isinstance(v, bool) and v == 1)
        if not ok:
            raise ActionError('view 只能填 true（只看状态：0 单位、不推进）；要推进请用 choose / until。')
        if any(k in action for k in ("choose", "focus", "buy", "until")):
            raise ActionError("view=true 只能用来看状态，不能和 choose/focus/buy/until 同时出现。")
        return {"view": True}

    payload: dict = {}
    dec = resp.get("decision") or {}
    choices = dec.get("choices") or []
    if "choose" in action:
        if not dec:
            raise ActionError('现在没有等待中的决定，不要填 choose；要继续可送 {"until":"decision"} 或 {"until":"year"}。')
        chosen = action["choose"].strip() if isinstance(action["choose"], str) else None
        if not chosen or chosen not in [c.get("key") for c in choices]:
            raise ActionError(f"choose={action['choose']!r} 不在当前选项中。可选：{_options_text(choices)}")
        payload["choose"] = chosen
    elif dec and choices:
        raise ActionError(f"有一个等待中的决定（{dec.get('id')}）：请填 choose。可选：{_options_text(choices)}")

    if "focus" in action:
        opts = (resp.get("focus") or {}).get("options") or []
        picked = action["focus"].strip() if isinstance(action["focus"], str) else None
        if not opts:
            raise ActionError("本步 focus 没有可选重心，请省略 focus。")
        if not picked or picked not in [x.get("key") for x in opts]:
            raise ActionError(f"focus={action['focus']!r} 不在可选重心里。可选：{_options_text(opts, name='name')}")
        payload["focus"] = picked

    if "buy" in action and action["buy"] is not None:
        raw = action["buy"]
        ids = [raw] if isinstance(raw, str) else raw
        if not isinstance(ids, (list, tuple)) or not all(isinstance(x, str) and x.strip() for x in ids):
            raise ActionError('buy 必须是支出表 id 的数组（或单个字符串），例如 "bike" 或 ["bike"]。')
        sheet = {s.get("id"): s for s in resp.get("sheet") or []}
        for b in ids:
            item = sheet.get(b.strip())
            if not item:
                raise ActionError(f"支出表里没有 {b!r}。现有：{', '.join(sheet) or '（空）'}")
            if item.get("can") is False:
                raise ActionError(f"支出表里 {b!r} 现在不可买：{item.get('why') or '此刻不能买'}。")
        if ids:
            payload["buy"] = [b.strip() for b in ids]

    if "until" in action and action["until"] is not None:
        u = action["until"].strip().lower() if isinstance(action["until"], str) else action["until"]
        if u in ("decision", "year"):
            payload["until"] = u
        else:
            if isinstance(u, bool) or isinstance(u, float):
                raise ActionError('until 只能是 "decision"、"year" 或一个整数年龄。')
            try:
                n = int(u)
            except (TypeError, ValueError):
                raise ActionError('until 只能是 "decision"、"year" 或一个整数年龄。') from None
            age = (resp.get("state") or {}).get("age")
            if isinstance(age, int) and not (age < n <= age + 25):
                raise ActionError(f"until={n} 超出范围：当前 {age} 岁，目标年龄须在 {age + 1}–{age + 25} 岁之间（单步最多推进 25 年）。")
            if n < 1:
                raise ActionError("until 的年龄必须是正整数。")
            payload["until"] = n

    if not payload:
        raise ActionError('没有可发给引擎的行动字段（say/note 只留本地）。只想看状态请回 {"view":true}（0 单位）；'
                          '要推进请填 choose 或 {"until":"decision"}（1 单位）。')
    return payload


# --------------------------------------------------------------------------- HTTP 客户端

class Client:
    """1in8b Engine API v1 的薄客户端。只有传输层失败（网络 / 502-504）才重试，业务错误原样抛出。"""

    def __init__(self, key: str | None = None, base: str | None = None, timeout: float = 120.0):
        self.key = key if key is not None else os.environ.get("ONEIN8B_API_KEY")
        self.base = (base or os.environ.get("ONEIN8B_BASE_URL") or BASE).rstrip("/")
        self.timeout = timeout

    def call(self, method: str, path: str, params: dict | None = None, body=None, retry: bool = False):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        headers = {"Accept": "application/json", "User-Agent": UA}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json; charset=utf-8"
        delays = [1.5, 4.0] if retry else []
        while True:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    raw = r.read().decode("utf-8")
            except urllib.error.HTTPError as e:
                text = e.read().decode("utf-8", "replace")
                try:
                    payload = json.loads(text)
                except ValueError:
                    payload = {"error": text[:300]}
                if not isinstance(payload, dict):
                    payload = {"error": str(payload)[:300]}
                if e.code in (502, 503, 504) and delays:
                    time.sleep(delays.pop(0))
                    continue
                raise ApiError(e.code, payload.get("code") or f"http_{e.code}", payload.get("error") or str(e), payload)
            except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, UnicodeDecodeError) as e:
                if delays:
                    time.sleep(delays.pop(0))
                    continue
                raise ApiError(0, "network", f"网络错误或响应中断（{e}）") from None
            break
        if not raw.strip():
            raise ApiError(0, "bad_json", "引擎返回了空响应；上一步可能已生效。请用同一行动原样重试（确定性重放，最坏多计 1 单位），不要换选项。")
        try:
            obj = json.loads(raw)
        except ValueError:
            raise ApiError(0, "bad_json", "引擎返回的不是合法 JSON；上一步可能已生效。请用同一行动原样重试（确定性重放，最坏多计 1 单位），不要换选项。") from None
        if not isinstance(obj, dict):
            raise ApiError(0, "bad_json", "引擎返回的 JSON 不是对象；上一步可能已生效。请用同一行动原样重试（确定性重放，最坏多计 1 单位）。")
        return obj

    def get(self, path: str, **params):
        """GET /api/v1/<path>（目录端点免金钥）。"""
        return self.call("GET", "/api/v1/" + path, params=params)

    def live(self, body: dict, retry: bool = True) -> dict:
        """POST /api/v1/live。单步/查看可安全重试；开局只有带 seed 时才确定性。"""
        return self.call("POST", "/api/v1/live", body=body, retry=retry)


# --------------------------------------------------------------------------- 会话：封存 token 唯一的家

class Session:
    """一段人生。文件里只有 token、开局条件、最近一次应答（已去 token）、用量。"""

    def __init__(self, path, state: dict | None = None):
        self.path = Path(path)
        self.state = state or {
            "version": 2, "created_at": now_iso(), "begin": {}, "token": None, "step": 0,
            "views": 0, "ended": False, "last": {}, "meta": {}, "usage": {},
        }

    @classmethod
    def begin(cls, client: Client, path, **begin) -> "Session":
        """出生：POST /live 开局并落盘。None 字段丢弃；有 seed 才允许传输层重试（否则重开会开出另一段人生）。"""
        s = cls(path)
        s.state["begin"] = {k: v for k, v in begin.items() if v is not None}
        s._apply(client.live(s.state["begin"], retry=bool(s.state["begin"].get("seed"))))
        s.save()
        return s

    @classmethod
    def load(cls, path) -> "Session":
        p = Path(path)
        if p.is_dir():
            raise SystemExit(f"{p} 是目录，不是会话文件；请换一个文件路径。")
        if not p.is_file():
            raise SystemExit(f"找不到会话文件：{p}（先 play.py new 开局）")
        try:
            state = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"会话文件读不了或已损坏：{p}（{e}）。换 --session，或直接 new 一段新的。") from None
        if not isinstance(state, dict):
            raise SystemExit(f"会话文件格式不对：{p}")
        return cls(p, state)

    @property
    def last(self) -> dict:
        return self.state["last"]

    @property
    def ended(self) -> bool:
        return bool(self.state["ended"])

    def _apply(self, resp: dict) -> None:
        """吃掉一个引擎应答：token 进 state，其余（已无 token）进 last。缺 token 时保留旧 token，绝不置空。"""
        token = resp.pop("token", None)
        if resp.get("ended"):
            self.state["token"] = None
        elif token:
            self.state["token"] = token
        elif not self.state["token"]:
            raise ApiError(0, "no_token", "引擎应答里没有封存 token，这段人生无法继续；请重新 new 一段。")
        self.state["ended"] = bool(resp.get("ended"))
        self.state["last"] = resp
        self.state["meta"] = resp.get("meta") or self.state["meta"]
        self.state["usage"] = resp.get("usage") or self.state["usage"]

    def step(self, client: Client, action: dict) -> dict:
        """本地校验 → 推进一个计费步（或 0 单位的 view）→ 落盘。返回去 token 的应答。"""
        payload = validate(self.last, action)
        if not self.state["token"]:
            raise ActionError("会话里没有可用的封存 token；这段人生不能继续，请 new 一段新的。")
        resp = client.live({"token": self.state["token"], **payload}, retry=True)
        self._apply(resp)
        if payload.get("view"):
            self.state["views"] += 1
        else:
            self.state["step"] += 1
        self.save()
        return self.last

    def view(self, client: Client) -> dict:
        """免费重看当前状态（0 单位）。"""
        return self.step(client, {"view": True})

    def save(self) -> None:
        """原子写：同目录临时文件（0600）→ fsync → replace；失败不留下含 token 的残片。"""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(self.state, ensure_ascii=False, indent=1))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, self.path)
        finally:
            try:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
            except OSError:
                pass


# --------------------------------------------------------------------------- 观察文本：模型看到的全部

def sv(v) -> str:
    """标量/容器 -> 紧凑中文。"""
    if v is None:
        return "—"
    if v is True or v is False:
        return "是" if v else "否"
    if isinstance(v, list):
        return "、".join(sv(x) for x in v) or "—"
    if isinstance(v, dict):
        return "；".join(f"{k}={sv(x)}" for k, x in v.items()) or "—"
    return str(v)


STATE_FIELDS = [
    ("name", "姓名"), ("sex", "性别", SEX), ("age", "年龄"), ("year", "年份"), ("born_year", "出生年"),
    ("born_in", "出生国"), ("country", "国家/地区"), ("city", "城市"), ("place", "居住地(城/乡)", PLACE),
    ("job", "工作代码"), ("job_name", "工作"), ("working", "在工作"), ("in_school", "在上学"),
    ("income_ppp", "年收入(PPP$)"), ("income_percentile", "收入全国百分位"), ("net_worth_ppp", "净财富(PPP$)"),
    ("health", "健康"), ("happiness", "幸福"), ("knowledge", "知识"), ("bonds", "羁绊"),
    ("education", "教育", EDU), ("partnered", "有伴侣"), ("married", "已婚"), ("partner", "伴侣"),
    ("children", "子女数"), ("kids", "子女"), ("mother", "母亲"), ("father", "父亲"),
    ("siblings", "兄弟姐妹"), ("household", "同住家庭"), ("who", "身份"), ("electricity_at_home", "家里有电"),
    ("home_owned", "有自己的住房"), ("abroad", "居住在国外"), ("refugee", "难民身份"),
]


def _state_lines(st: dict) -> list[str]:
    known = {f[0] for f in STATE_FIELDS}
    rows = []
    for field in STATE_FIELDS:
        key, label = field[0], field[1]
        if key not in st or (st[key] is None and key == "income_percentile"):
            continue
        val = st[key]
        if key in ("partner", "kids") and not val:
            continue
        if len(field) == 3 and isinstance(val, str):
            val = field[2].get(val, val)
        rows.append(f"  {label}: {sv(val)}")
    rows += [f"  {k}: {sv(v)}" for k, v in st.items() if k not in known]  # 引擎以后新增的字段
    return rows


def render(resp: dict, step: int = 0) -> str:
    """把去 token 的应答渲染成模型读的纯文本观察（自包含：状态 + 本段事件 + 所有可选项）。"""
    meta, usage, ended = resp.get("meta") or {}, resp.get("usage") or {}, bool(resp.get("ended"))
    out = [
        f"=== 1in8b 人生模拟 · 文本观察 === | 第 {step} 步 | {'已结束' if ended else '进行中'} | "
        f"engine {meta.get('engine', '?')} | 本月已用 {usage.get('used', '?')}/{usage.get('quota', '?')} 单位 | "
        f"本次 {usage.get('this_call', '?')} 单位",
        f"说明: {meta.get('simulated', 'simulated lives; not real people')}",
        "",
        "【当前状态】",
        *_state_lines(resp.get("state") or {}),
        "",
        "【自上次行动以来发生的事】",
    ]
    events = resp.get("events") or []
    for e in events:
        if isinstance(e, (list, tuple)) and len(e) >= 2:
            src = e[2] if len(e) > 2 else None
            out.append(f"  [年龄 {e[0]}] {e[1]}" + (f"（{src}）" if src else ""))
        else:
            out.append(f"  {e}")
    if not events:
        out.append("  （没有新的事件文字）")

    if resp.get("met"):
        out += ["", "【世界带来的事 met】"]
        for m in resp["met"]:
            kind = m.get("kind", "")
            line = f"  [年龄 {m.get('age')}" + (f" · {m['year']}年] " if m.get("year") else "] ")
            line += f"{MET.get(kind, kind)}（{kind}）"
            extra = [f"{k}={m[k]}" for k in ("severe", "near", "what") if m.get(k) is not None]
            out.append(line + (" | " + "；".join(extra) if extra else ""))

    if ended:
        d = resp.get("death") or {}
        cause = d.get("cause")
        cause_txt = f"{CAUSES.get(cause, cause)}（{cause}）" if cause else "未知"
        out += ["", "【人生已结束】",
                f"  去世年龄: {d.get('age')} | 死因: {cause_txt} | 去世地点: {d.get('where')}"]
        return "\n".join(out) + "\n"

    dec = resp.get("decision")
    if dec:
        out += ["", "【等待你的决定】", f"  决定卡: {dec.get('id')}", f"  问题: {dec.get('question')}"]
        if dec.get("about"):
            out.append(f"  关于: {dec.get('about')}")
        if dec.get("fact"):
            out.append(f"  事实: {dec.get('fact')}")
        out.append("  选项（把 key 填进 choose）:")
        for c in dec.get("choices") or []:
            out.append(f'  - key="{c.get("key")}" | {c.get("label")}' + (f" | 备注: {c['note']}" if c.get("note") else ""))

    focus = resp.get("focus") or {}
    opts = focus.get("options") or []
    if focus and (opts or focus.get("now")):
        out += ["", "【年度重心 focus（可选，填 key）】", f"  当前: {focus.get('now') or '—'}"]
        out += [f'  - key="{o.get("key")}" | {o.get("name")} | does={o.get("does")}' for o in opts]
        if not opts:
            out.append("  （本步没有可选重心，请省略 focus）")
    elif focus:
        out += ["", "【年度重心 focus（可选，填 key）】", "  本步 focus 没有列出选项，可省略 focus。"]

    sheet = resp.get("sheet") or []
    if sheet:
        out += ["", "【支出表 sheet（可选，把 id 放进 buy 数组）】"]
        for it in sheet:
            out.append(f'  - id="{it.get("id")}" | {it.get("name")} | does={it.get("does")}；'
                       f'price_ppp={sv(it.get("price_ppp"))}；can={sv(it.get("can") is not False)}；why={it.get("why") or "—"}')
    return "\n".join(out) + "\n"


def render_rejection(reason: str) -> str:
    """本地拒绝（或引擎软错误）后回给模型的文本；强调没有生效、没有扣单位。"""
    return ("【上一步行动被拒绝，未发送给游戏、未消耗单位】\n原因: " + reason +
            "\n请根据上面的观察修正，重新只输出一个合法的 JSON 对象。")
