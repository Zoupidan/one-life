#!/usr/bin/env python3
"""agent.py — 让任意 OpenAI 兼容的大模型自动过完一生。

    export LLM_API_KEY=...                          # 你的聊天模型服务金钥（只在环境变量里）
    export LLM_BASE_URL=https://api.openai.com/v1   # 任何兼容 /chat/completions 的服务
    export LLM_MODEL=gpt-4o-mini
    python getkey.py                                # 首次：自动领一把 1in8b 金钥
    python agent.py --run-dir runs/auto --country CHN --seed 7 --lang zh

模型每回合只收到一段纯文本观察，只回一个小 JSON 行动；它永远看不到引擎金钥和封存 token。
记录写在 <run-dir>/turns.jsonl（逐回合观察、模型原文、行动、用量），会话在 <run-dir>/session.json。
中断后加 `--resume` 接着走。退出码：0 走完/达到上限；2 引擎或模型服务错误；3 连续无效行动；4 用法错误；130 Ctrl-C。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import onein8b as o

SYSTEM = """你在过一段被模拟的人生（1in8b 人生模拟）。你就是这个人，按他所处的时代、家庭、身体与境遇一步一步活下去。\
不要总结、不要解释、不要扮演助手，只做决定。

每回合你会看到一份纯文本观察：当前状态、刚发生的事、等待你的决定、可选的年度重心、支出表。
只回复一个 JSON 对象，不要代码块，不要前后缀。字段（全部可选，但别填观察里不存在的 key/id）：
- choose: 决定卡里某个选项的 key（有等待中的决定时必填）
- focus: 年度重心里某个选项的 key
- buy: 支出表里可买条目的 id 数组
- until: "decision"（默认，走到下一个决定）、"year"（到下一个生日）或一个年龄数字（最多向前 25 年）
- say: 一句内心话，只留在本地记录里，不会发给游戏

规则：只能用观察里列出的 key 与 id，不要编造；没有决定就别填 choose；view 只能单独使用（{"view":true}，0 单位）；
say/note 之外不要发明字段，也不要发送 token/key 之类的系统字段。若收到「行动被拒绝」：那一步没有生效也没有扣单位，\
按原因改正后再回一个 JSON。人生在观察标出【人生已结束】时终止，此时不必再行动。"""

SOFT_CODES = {"bad_request", "live_state", "plan_size"}   # 引擎软错误：不致命，改一下行动就能继续
BEGIN_FLAGS = {"country": str, "seed": int, "lang": str, "year": int, "place": str, "fifth": int, "sex": str, "age": int}


class LlmError(Exception):
    """模型服务调用失败（主程序把它变成退出码 2，并记进日志）。"""


def chat(messages: list[dict], *, base: str, key: str, model: str, temperature: float) -> str:
    """调一次 /chat/completions，返回助手文本。429/5xx 重试两次。"""
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode("utf-8")
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    delays = [2.0, 6.0]
    while True:
        try:
            req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=180) as r:
                raw = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            detail = re.sub(r"[\x00-\x1f]+", " ", e.read().decode("utf-8", "replace")[:300]).replace(key, "[REDACTED]")
            if e.code in (429, 500, 502, 503, 504) and delays:
                time.sleep(delays.pop(0))
                continue
            raise LlmError(f"模型服务 HTTP {e.code}：{detail or e.reason}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if delays:
                time.sleep(delays.pop(0))
                continue
            raise LlmError(f"连不上模型服务（{e}）") from None
        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError):
            raise LlmError(f"模型服务回了看不懂的内容：{raw[:200]!r}") from None
        if not isinstance(content, str):
            raise LlmError("模型回复的 content 不是文本。")
        return content


def _is_view(action: dict) -> bool:
    v = action.get("view")
    return v is True or (isinstance(v, str) and v.strip().lower() in o.TRUTHY) or (isinstance(v, int) and not isinstance(v, bool) and v == 1)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="agent.py", description="用任意 OpenAI 兼容模型自动过完一段 1in8b 人生。")
    ap.add_argument("--run-dir", default="runs/auto", help="一次实验的目录（session.json / turns.jsonl）")
    ap.add_argument("--resume", action="store_true", help="接着 <run-dir>/session.json 里没走完的人生继续")
    ap.add_argument("--begin", default=None, help="完整开局 JSON 对象（与 play.py new 相同）")
    for name, typ in BEGIN_FLAGS.items():
        ap.add_argument("--" + name, type=typ)
    ap.add_argument("--future", action="store_true", help="生于今天、走进未来世界")
    ap.add_argument("--max-turns", type=int, default=80, help="最多走多少个计费回合（默认 80；完整一生通常 40–60）")
    ap.add_argument("--max-invalid", type=int, default=3, help="连续无效行动多少次后停止（默认 3）")
    ap.add_argument("--context-turns", type=int, default=6, help="模型上下文保留最近几个回合（默认 6，至少 1）")
    ap.add_argument("--max-views", type=int, default=3, help="连续查看状态（view，0 单位）超过多少次就提示模型推进（默认 3）")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL", "gpt-4o-mini"))
    ap.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"))
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--key-file", default=None, help="1in8b 金钥文件（默认 ONEIN8B_API_KEY 或仓库根 .key）")
    args = ap.parse_args(argv)

    if args.context_turns < 1 or args.max_turns < 1 or args.max_invalid < 1:
        print("--context-turns / --max-turns / --max-invalid 至少为 1。", file=sys.stderr)
        return 4
    llm_key = os.environ.get("LLM_API_KEY")
    if not llm_key:
        print("缺少 LLM_API_KEY：先 export LLM_API_KEY='你的聊天模型金钥'（LLM_BASE_URL / LLM_MODEL 可选）。", file=sys.stderr)
        return 4

    run_dir = Path(args.run_dir)
    session_path = run_dir / "session.json"
    if args.resume:
        if not session_path.is_file():
            print(f"--resume 需要已有的 {session_path}；没有就先去 new 一段。", file=sys.stderr)
            return 4
    elif session_path.is_file():
        try:
            old = json.loads(session_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        if not isinstance(old, dict) or not old.get("ended"):
            print(f"{session_path} 里还有一段没走完的人生。加 --resume 接着走，或换一个 --run-dir。", file=sys.stderr)
            return 4

    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "turns.jsonl"
    if not args.resume and log_path.is_file():
        log_path.rename(log_path.with_name(f"turns.{time.strftime('%Y%m%d-%H%M%S')}.jsonl"))
    if not log_path.exists():
        log_path.touch()
    try:
        os.chmod(log_path, 0o600)
    except OSError:
        pass

    try:
        client = o.Client(o.load_key(key_file=args.key_file))
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 4
    llm = dict(base=args.base_url, key=llm_key, model=args.model, temperature=args.temperature)

    def log(rec: dict) -> None:
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    try:
        if args.resume:
            s = o.Session.load(session_path)
            if s.ended:
                print("这段人生已经结束了；换一个 --run-dir 或去掉 --resume 开新的一段。")
                return 0
        else:
            begin = {k: getattr(args, k) for k in BEGIN_FLAGS if getattr(args, k) is not None}
            try:
                begin = {**begin, **({"future": 1} if args.future else {}), **json.loads(args.begin or "{}")}
            except ValueError:
                print("--begin 不是合法的 JSON。", file=sys.stderr)
                return 4
            if not isinstance(begin, dict):
                print("--begin 必须是 JSON 对象。", file=sys.stderr)
                return 4
            s = o.Session.begin(client, session_path, **begin)
            log({"n": 0, "kind": "begin", "at": o.now_iso(), "begin": begin, "usage": s.state["usage"]})
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 4
    except o.ApiError as e:
        print("开局失败：", e, file=sys.stderr)
        return 2
    except OSError as e:
        print(f"会话写不进磁盘：{e}", file=sys.stderr)
        return 4

    messages: list[dict] = [{"role": "system", "content": SYSTEM}]
    turn, invalid, views_in_row = 0, 0, 0

    def reject(reason: str, reply: str) -> int | None:
        """把一次被拒的行动回喂给模型；连续太多次就返回退出码 3。"""
        nonlocal invalid
        invalid += 1
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": o.render_rejection(reason)})
        log({"n": s.state["step"], "kind": "rejected", "at": o.now_iso(), "reason": reason, "reply": reply})
        print(f"  ! 被拒（{invalid}/{args.max_invalid}）：{reason}", file=sys.stderr)
        if invalid >= args.max_invalid:
            print("连续无效行动过多，已停止。加 --resume 可接着尝试。", file=sys.stderr)
            return 3
        return None

    while not s.ended and turn < args.max_turns:
        messages.append({"role": "user", "content": o.render(s.last, s.state["step"])})
        try:
            reply = chat(messages, **llm)
        except LlmError as e:
            log({"n": s.state["step"], "kind": "llm_error", "at": o.now_iso(), "error": str(e)})
            print(f"模型服务失败：{e}。已完成的部分已保存，可加 --resume 续跑。", file=sys.stderr)
            return 2

        try:
            action = o.parse_action(reply)
            resp = s.step(client, action)
        except o.ActionError as e:
            code = reject(str(e), reply)
            if code is not None:
                return code
            continue
        except o.ApiError as e:
            if e.code in SOFT_CODES:
                code = reject(f"引擎拒绝了这一步（{e}）：{e.message}。请按观察里的真实 key/id 修正后再回一个 JSON。", reply)
                if code is not None:
                    return code
                continue
            log({"n": s.state["step"], "kind": "fatal", "at": o.now_iso(), "error": str(e)})
            print("引擎错误：", e, file=sys.stderr)
            return 2
        except OSError as e:
            print(f"会话写不进磁盘：{e}。这一步可能已计费，先看 session.json 再决定。", file=sys.stderr)
            return 4

        invalid = 0
        st = resp.get("state") or {}
        u = s.state["usage"]
        messages.append({"role": "assistant", "content": reply})
        keep = 1 + 2 * args.context_turns
        if len(messages) > keep:
            messages = [messages[0]] + messages[-(keep - 1):]

        if _is_view(action):
            views_in_row += 1
            log({"n": s.state["step"], "kind": "view", "at": o.now_iso(), "usage": u})
            print(f"  · 查看状态（0 单位；连续第 {views_in_row} 次）")
            if views_in_row > args.max_views:
                messages.append({"role": "user", "content": '（提示：已经连续查看了好几次。请直接做决定：在有等待决定时填 choose，如 {"choose":"<key>"}。）'})
            continue

        views_in_row, turn = 0, turn + 1
        log({"n": s.state["step"], "kind": "step", "at": o.now_iso(), "age": st.get("age"), "year": st.get("year"),
             "action": action, "say": action.get("say"), "reply": reply, "ended": s.ended, "usage": u})
        print(f"#{s.state['step']:>2} {st.get('age', '?'):>2}岁 {st.get('year', '?')} "
              f"健康{st.get('health')} 幸福{st.get('happiness')} 知识{st.get('knowledge')} 羁绊{st.get('bonds')} "
              f"· 已用 {u.get('used')}/{u.get('quota')}" + (" · 人生结束" if s.ended else ""))

    if s.ended and s.last.get("death"):
        d = s.last["death"]
        print(f"走完了：{d.get('age')} 岁，{o.CAUSES.get(d.get('cause'), d.get('cause'))}。记录在 {log_path.resolve()}")
    elif not s.ended:
        print(f"达到 --max-turns={args.max_turns}，人生还没走完；用 --resume 继续。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n已中断；人生停在上一回合，用 --resume 继续。", file=sys.stderr)
        raise SystemExit(130)
