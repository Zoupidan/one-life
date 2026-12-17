#!/usr/bin/env python3
"""play.py — 命令行里的 1in8b 文本对局桥。

    python getkey.py                       # 第一次用：自动领一把自己的免费金钥 → .key
    python play.py new --country CHN --year 2000 --place town --fifth 3 --seed 20000101 --lang zh
    python play.py action '{"choose":"cur"}'
    python play.py action '{"choose":"act","focus":"study","buy":["dinner"],"until":"decision"}'
    python play.py view                    # 免费重看当前状态，0 单位
    python play.py show                    # 离线重看最后一次观察（不联网、不要金钥）
    python play.py status                  # 这段人生走到哪了、用了多少单位（不联网）

每次 action 只打印给模型的纯文本观察；金钥与封存 token 都不会出现在屏幕上。
退出码：0 成功；2 引擎/网络错误；3 行动被拒（未发送、未扣单位）；4 用法错误或会话冲突。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import onein8b as o

DEFAULT_SESSION = Path(__file__).resolve().parent / "runs" / "session.json"
NEW_FLAGS = {"country": str, "seed": int, "lang": str, "sex": str, "year": int,
             "place": str, "fifth": int, "age": int}


class _Parser(argparse.ArgumentParser):
    """参数错误统一走退出码 4，不和「2 引擎错误」混在一起。"""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"{self.prog}: 参数错误：{message}", file=sys.stderr)
        raise SystemExit(4)


def _hint(err: o.ApiError) -> str:
    """把引擎错误翻译成一句人话 + 下一步怎么办。"""
    if err.status == 401:
        return "金钥缺失、写错或已轮换。检查 ONEIN8B_API_KEY / --key-file / .key，或运行 `python getkey.py` 领一把新的。"
    if err.code == "month":
        return f"这把金钥本月额度用完了（{err.payload.get('resets') or '下月'} 重置）。别再开新人生；等下月或升级方案。"
    if err.code == "rate":
        return "调用太密（每分钟 30 次）。等一分钟再继续。"
    if err.code == "free_day":
        return "免费池今天的共享额度用完了（所有免费金钥共用）。明天（UTC 次日）再继续。"
    if err.code == "token":
        return "封存 token 无效、过期（90 天）或损坏：这段人生无法继续，只能重新 new。"
    if err.code == "live_state":
        return "行动与引擎当前状态不符（这一步没有推进）：先 `view` 看最新观察，再照观察里的 key/id 改行动。"
    if err.code == "bad_json":
        return str(err)
    if err.status == 0:
        return "网络超时/中断，上一步结果未知：不要换选项，用同一行动原样重试（确定性重放，最坏多计 1 单位）；如果刚 new，先查额度再决定。"
    return f"{err}。可先 `view` 看当前观察；仍不行就 `show` 看上次观察，或重新 new。"


def _print_json(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=1))


def build_parser() -> _Parser:
    common = _Parser(add_help=False)
    common.add_argument("--session", default=str(DEFAULT_SESSION), help="会话文件（默认 runs/session.json）")
    common.add_argument("--key-file", default=None, help="金钥文件（默认读 ONEIN8B_API_KEY 或仓库根 .key）")
    common.add_argument("--json", action="store_true", help="输出脱敏原始 JSON 而不是文本观察")

    ap = _Parser(prog="play.py", description="1in8b 文本协议桥：让模型只靠文本过完一生。",
                 epilog="还没有金钥？运行 `python getkey.py` 自动领一把；或自己给 api@1in8b.life 发一封任意内容的邮件。")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_Parser)

    p = sub.add_parser("new", parents=[common], help="出生：开局一段新人生（默认按真实出生比例随机抽取）")
    p.add_argument("--begin", default=None, help='完整开局 JSON 对象，如 \'{"country":"CHN","year":2000,"seed":7,"lang":"zh"}\'')
    p.add_argument("--country", help="出生国 ISO3（CHN / KOR / NGA …）")
    p.add_argument("--seed", type=int, help="整数种子：同引擎版本 + 同种子 = 同一段人生")
    p.add_argument("--lang", help="语言码（zh 为繁体中文，另有 en/ko/ja 等 20 种）")
    p.add_argument("--sex", choices=["female", "male"])
    p.add_argument("--year", type=int, help="出生年份 1950–2025（过去的世界，开局 2 单位）")
    p.add_argument("--place", choices=["town", "village"])
    p.add_argument("--fifth", type=int, choices=[1, 2, 3, 4, 5], help="家庭收入五等分，1 最穷")
    p.add_argument("--age", type=int, help="不从出生开始，从今天活着的某岁开始")
    p.add_argument("--future", action="store_true", help="生于今天、走进未来世界")
    p.add_argument("--force", action="store_true", help="覆盖同一会话文件里尚未结束的人生")

    p = sub.add_parser("action", parents=[common], help="走一步：传入一个 JSON 行动（也接受模型带前后缀的原文）")
    p.add_argument("action", help='如 \'{"choose":"cur","focus":"study","until":"decision"}\'')
    sub.add_parser("view", parents=[common], help="免费重看当前状态（0 单位）")
    sub.add_parser("show", parents=[common], help="离线重看最后一次观察（不联网、不需要金钥）")
    sub.add_parser("status", parents=[common], help="这段人生走到哪了、用了多少单位（不联网、不需要金钥）")
    return ap


def _load_session(session_path: Path) -> o.Session | int:
    try:
        return o.Session.load(session_path)
    except SystemExit as e:
        print(str(e), file=sys.stderr)
        return 4


def _begin_conditions(args) -> dict:
    begin = {k: getattr(args, k) for k in NEW_FLAGS if getattr(args, k, None) is not None}
    if getattr(args, "future", False):
        begin["future"] = 1
    return begin


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = build_parser().parse_args(argv)
    session_path = Path(args.session)

    if args.cmd == "show":
        s = _load_session(session_path)
        if isinstance(s, int):
            return s
        if not s.last:
            print("这个会话还没有任何观察。", file=sys.stderr)
            return 4
        print(json.dumps(s.last, ensure_ascii=False, indent=1) if args.json else o.render(s.last, s.state["step"]))
        return 0

    if args.cmd == "status":
        s = _load_session(session_path)
        if isinstance(s, int):
            return s
        st = (s.last or {}).get("state") or {}
        u = s.state.get("usage") or {}
        if args.json:
            _print_json({"session": str(session_path), "begin": s.state.get("begin"), "step": s.state.get("step"),
                         "views": s.state.get("views"), "ended": s.ended, "usage": u, "state": st})
            return 0
        print(f'{st.get("name", "?")} · {st.get("age", "?")} 岁 · {st.get("year", "?")} 年 · '
              f'{"已结束" if s.ended else "进行中"} · 计费步 {s.state.get("step")} · 查看 {s.state.get("views")}')
        print(f'本月已用 {u.get("used", "?")}/{u.get("quota", "?")} 单位 · 会话 {session_path}')
        return 0

    # 下面三个命令才会联网、才需要金钥
    client = o.Client(o.load_key(key_file=args.key_file))

    if args.cmd == "new":
        if session_path.is_dir():
            print(f"--session 指向目录：{session_path}；请给一个文件路径。", file=sys.stderr)
            return 4
        if session_path.is_file():
            try:
                old = json.loads(session_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                print(f"已有会话文件读不了或已损坏：{session_path}（{e}）。加 --force 覆盖，或换 --session。", file=sys.stderr)
                return 4
            if not isinstance(old, dict) or not old.get("ended"):
                if not args.force:
                    step = old.get("step", 0) if isinstance(old, dict) else "?"
                    print(f"{session_path} 里还有一段没走完的人生（{step} 步）。接着走用 action / view；"
                          f"想另开一段请换 --session，或加 --force 覆盖。", file=sys.stderr)
                    return 4
        begin = _begin_conditions(args)
        if args.begin:
            try:
                extra = json.loads(args.begin)
            except ValueError:
                print("--begin 不是合法的 JSON。", file=sys.stderr)
                return 4
            if not isinstance(extra, dict):
                print("--begin 必须是 JSON 对象（不能是数组/字符串/数字/null）。", file=sys.stderr)
                return 4
            begin = {**begin, **extra}
        try:
            session_path.parent.mkdir(parents=True, exist_ok=True)
            probe = session_path.with_name(session_path.name + ".probe")
            probe.write_text("", encoding="utf-8")
            probe.unlink()
        except OSError as e:
            print(f"会话文件所在目录不可写：{e}", file=sys.stderr)
            return 4
        try:
            s = o.Session.begin(client, session_path, **begin)
        except o.ApiError as e:
            print(_hint(e), file=sys.stderr)
            return 2
        except OSError as e:
            print(f"金钥已扣、但会话没写进磁盘：{e}。检查磁盘/权限后重新 new（换 --session）。", file=sys.stderr)
            return 4
        print(json.dumps(s.last, ensure_ascii=False, indent=1) if args.json else o.render(s.last, 0))
        return 0

    s = _load_session(session_path)
    if isinstance(s, int):
        return s
    if s.ended:
        print("这段人生已经结束。用 `show` 看最后的观察，或 `new` 另开一段。", file=sys.stderr)
        return 4

    try:
        if args.cmd == "view":
            resp = s.view(client)
        else:
            try:
                action = json.loads(args.action)
            except ValueError:
                action = o.parse_action(args.action)
            resp = s.step(client, action)
    except o.ActionError as e:
        print(o.render_rejection(str(e)), file=sys.stderr)
        return 3
    except o.ApiError as e:
        print(_hint(e), file=sys.stderr)
        return 2
    except OSError as e:
        print(f"写会话文件失败：{e}。这一步可能已计费：先 `show` 看状态，别急着重发。", file=sys.stderr)
        return 4

    print(json.dumps(resp, ensure_ascii=False, indent=1) if args.json else o.render(resp, s.state["step"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
