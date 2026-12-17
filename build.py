# -*- coding: utf-8 -*-
"""《万宇》第 001 期 —— 纸质杂志 / 极简编辑部风格的单文件离线 HTML 生成器。

用法（在项目根目录）：  python build.py
输出：                  life/index.html（以及 life/journal.md）

只读取 life/turns.jsonl（已脱敏的逐回合记录）；不读取、不输出任何金钥或封存 token；
页面不引用任何外部字体、图片、CDN 或脚本。

版式参考（仅借鉴排版与交互配方，代码、图形与文案均为本项目原创重写）：
  1. Compass Travel（Tooplate） https://www.tooplate.com/view/2164-compass
     → 大留白章节扉页、首字下沉前言、无圆角细线分隔、IntersectionObserver 淡入 + 减少动态回退
  2. Dispatch（uiCookies） https://uicookies.com/downloads/dispatch
     → :root 设计变量、顶部阅读进度条、pull-quote、零依赖的内联图形
  3. deck-guizang-editorial（LobeHub） https://lobehub.com/it/skills/nexu-io-html-anything-deck-guizang-editorial
     → Kraft / Dune 纸色与墨色思路、不用渐变/阴影/圆角、kicker 大字距、右下角 folio 页码
  4. Labels and color（design-and-copy-skills） https://github.com/thewyattbrocato/design-and-copy-skills/raw/refs/heads/main/skills/chart-design/references/labels-and-color.md
     → 线尾直接标注而非图例、仅保留横向细网格、注释贴近数据点、单序列图不用图例
  5. état-transfo-digitale-2026（Dav0426） https://github.com/Dav0426/etat-transfo-digitale-2026/
     → 纯 SVG 手绘感图表 + 原生 JS 读数 + prefers-reduced-motion 直接显示最终值
  另参考 NYT Snow Fall 的分部导航语法：https://interfacelineage.com/nyt-snow-fall-scrollytelling
"""
from __future__ import annotations

import html
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
SRC = ROOT / "life" / "turns.jsonl"
OUT = ROOT / "life" / "index.html"

ISSUE = "第 001 期"
TITLE = "万宇"
SUBTITLE = "一个人的一生，六十个选择"

# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------


def esc(s) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def norm(s) -> str:
    """引擎文字里的地名表述按规范统一（仅此一处改动，其余照录）。"""
    s = "" if s is None else str(s)
    return s.replace("台灣", "中國台灣").replace("台湾", "中国台湾")


def tesc(s) -> str:
    """引擎/批注文本：先规范化再转义。"""
    return esc(norm(s))


def wan(v) -> str:
    try:
        v = float(v or 0)
    except Exception:
        return str(v)
    if abs(v) >= 10000:
        return f"{v / 10000:.1f} 万"
    return f"{v:,.0f}"


def pad2(n) -> str:
    return f"{int(n):02d}"


def json_wrap(s: str) -> str:
    """转义 JSON 文本，并在逗号后换行（复制出来仍是合法 JSON：换行属于空白）。"""
    return esc(s).replace(",", ",<br>")


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------


def load_records():
    rows = [json.loads(line) for line in SRC.read_text(encoding="utf-8").splitlines() if line.strip()]
    recs = []
    for i, t in enumerate(rows):
        prev = rows[i - 1] if i > 0 else None
        a = t.get("answer") or {}
        st = a.get("state") or {}
        act = t.get("action") or {}
        pdec = ((prev or {}).get("answer") or {}).get("decision") if prev else None
        pfoc = ((prev or {}).get("answer") or {}).get("focus") if prev else None
        psh = ((prev or {}).get("answer") or {}).get("sheet") if prev else None
        pdec = pdec if isinstance(pdec, dict) else None
        pfoc = pfoc if isinstance(pfoc, dict) else None
        psh = psh if isinstance(psh, list) else []

        ck = act.get("choose")
        clabel, alts = None, []
        if ck and pdec:
            for c in pdec.get("choices") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("key") == ck:
                    clabel = c.get("label")
                else:
                    alts.append((c.get("key"), c.get("label")))
        fk = act.get("focus")
        flabel = None
        if fk and pfoc:
            for o in pfoc.get("options") or []:
                if isinstance(o, dict) and o.get("key") == fk:
                    flabel = o.get("name")
                    break
        buys = []
        if act.get("buy"):
            ids = act.get("buy")
            ids = ids if isinstance(ids, list) else [ids]
            for bid in ids:
                name = next((it.get("name") for it in psh if isinstance(it, dict) and it.get("id") == bid), None)
                buys.append(name or str(bid))

        events = []
        for e in a.get("events") or []:
            if isinstance(e, (list, tuple)) and len(e) >= 2:
                src = e[2] if len(e) > 2 and e[2] else None
                events.append({"age": e[0], "text": norm(e[1]), "src": norm(src) if src else None})
            elif isinstance(e, str):
                events.append({"age": None, "text": norm(e), "src": None})

        recs.append(
            {
                "n": t["n"],
                "note": t.get("note") or "",
                "say": t.get("say") or "",
                "state": st,
                "age": st.get("age"),
                "year": st.get("year"),
                "ck": ck,
                "clabel": norm(clabel) if clabel else None,
                "alts": [(k, norm(v)) for k, v in alts],
                "pdec": pdec,
                "fk": fk,
                "flabel": norm(flabel) if flabel else None,
                "buys": [norm(b) for b in buys],
                "events": events,
                "met": a.get("met") or [],
                "ended": bool(a.get("ended")),
                "death": a.get("death"),
                "usage": a.get("usage") or {},
            }
        )
    return recs, rows


CHAPTERS = [
    dict(
        id="ch1", no="01", name="童年", en="CHILDHOOD", lo=0, hi=14, y0=2000, y1=2014, folio="P.09", tint="#8f6226",
        keys=["泥土", "棋盘", "远方"],
        lede="两岁那年，他先学会了看：一把泥土、一颗小石头，能盯上好一阵子。五岁把日子写下来，七岁把捡到的钱包交给派出所，八岁听说远方发生了大地震。再往后的事——围棋、大雪、第一次上网——要等到下一章开头，引擎才一次还给他。",
    ),
    dict(
        id="ch2", no="02", name="少年", en="ADOLESCENCE", lo=15, hi=21, y0=2015, y1=2021, folio="P.15", tint="#5f6f3a",
        keys=["落榜", "夜校", "围棋"],
        lede="高中没考上。十五岁进汽车零件工厂，白天守着产线，晚上去夜校；十七岁拿回同等学力文凭，十八岁考上大学信息工程系。十九岁那年，他在路边把倒下的人送去医院，也决定这辈子不骑机车。",
    ),
    dict(
        id="ch3", no="03", name="青年", en="EARLY ADULTHOOD", lo=22, hi=29, y0=2022, y1=2029, folio="P.23", tint="#3c7468",
        keys=["毕业", "蔡静", "可欣"],
        lede="疫情里大学毕业，也送走奶奶；申请美国博士被拒，转做工业工程师。二十五岁和蔡静交往，二十六岁结婚，二十七岁可欣出生——他减少工作改做兼职，把时间留给女儿。二十八岁，在父母帮衬下买下自己的小房子。",
    ),
    dict(
        id="ch4", no="04", name="壮年", en="PRIME", lo=30, hi=39, y0=2030, y1=2039, folio="P.33", tint="#a85926",
        keys=["首席工程师", "夜间博士班", "告别"],
        lede="三十岁升任首席工程师，三十一岁婚姻亮起红灯——他没有放手，而是和蔡静一起走进咨询室。三十三岁开始读夜间博士班，三十八岁拿到学位；也在那几年，送走十三岁的豆豆和五十六岁的父亲，学会在电话里对母亲说谢谢。",
    ),
    dict(
        id="ch5", no="05", name="中年", en="MIDLIFE", lo=40, hi=50, y0=2040, y1=2050, folio="P.43", tint="#a63a28",
        keys=["落选", "申诉", "遗嘱与画笔"],
        lede="可欣问他：钱很多就会幸福吗？他说爸爸也还不清楚，我们一起想。三次应聘教职、两次报名太空人，都落选了；他为被上司羞辱的自己正式申诉，也为口音被嘲的同事开口。五十岁那年，他写下遗嘱，把五分之一财产留给穷孩子的奖学金，然后第一次拿起画笔。",
    ),
    dict(
        id="ch6", no="06", name="退休", en="RETIREMENT", lo=51, hi=75, y0=2051, y1=2075, folio="P.55", tint="#6d4636",
        keys=["画画", "母亲", "托举"],
        lede="五十一岁减为兼职，五十四岁辞去工作，靠存款过日子。他把年迈的母亲接来同住，送走球球，又迎来毛毛；母亲九十二岁离开。可欣结婚、买房、生下诗涵，他一次次把钱递过去——也第一次把自己的画挂上了咖啡店的墙。",
    ),
    dict(
        id="ch7", no="07", name="暮年", en="OLD AGE", lo=76, hi=200, y0=2076, y1=2090, folio="P.67", tint="#1f1b16",
        keys=["糖尿病", "绿植", "终点"],
        lede="七十八岁，糖尿病确诊；毛毛也走了，他在它窗边的位置放了一盆绿植。八十九岁中风，重新学走路和说话；九十岁那年，可欣搬来和他同住，每天晚上餐桌都很热闹。2090 年，一场腹泻疾病带走了他。",
    ),
]

MET_LABEL = {
    "earthquake": "地震", "economic_crisis": "经济危机", "pandemic": "大流行", "flood": "洪水",
    "heatwave": "热浪", "drought": "干旱", "storm": "风暴", "war": "战争", "famine": "饥荒",
}


def chapter_of(age) -> str:
    if age is None:
        return "ch1"
    for c in CHAPTERS:
        if c["lo"] <= age <= c["hi"]:
            return c["id"]
    return "ch7"


# ---------------------------------------------------------------------------
# SVG：主图（四条曲线）
# ---------------------------------------------------------------------------

SERIES = [
    ("health", "健康", "#1f6f68"),
    ("happiness", "幸福", "#b5432a"),
    ("knowledge", "知识", "#2f4f7a"),
    ("bonds", "羁绊", "#8f6520"),
]

MIND = dict(W=1080, H=488, L=56, R=150, T=96, B=46, x0=0, x1=92)
WEALTH = dict(W=540, H=330, L=64, R=82, T=36, B=40, x0=0, x1=92)
INCOME = dict(W=540, H=330, L=64, R=30, T=40, B=40, x0=0, x1=92)

# 标注：引擎事件里的年龄 + 短标签
ANNOT = [
    (15, "落榜进厂"),
    (18, "夜校考上大学"),
    (26, "结婚"),
    (27, "可欣出生"),
    (38, "博士毕业"),
    (50, "拿起画笔"),
    (54, "退休"),
    (90, "终点"),
]


def distinct_age_points(recs):
    """每个年龄取最后一次行动后的状态（同一年里连续的回合合并为一年末）。"""
    d = {}
    for r in recs:
        d[r["age"]] = r
    return [d[a] for a in sorted(d)]


def chart_mind(pts) -> str:
    g = MIND
    W, H, L, R, T, B = g["W"], g["H"], g["L"], g["R"], g["T"], g["B"]
    x0, x1 = g["x0"], g["x1"]
    plot_b = H - B
    plot_r = W - R

    def xs(a):
        return L + (a - x0) / (x1 - x0) * (plot_r - L)

    def ys(v):
        return T + (1 - v / 100.0) * (plot_b - T)

    o = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="折线图：健康、幸福、知识、羁绊四项状态随年龄（0 到 90 岁）的变化。知识长期稳定在 80 到 93；健康在 70 岁后下降，90 岁为 32；幸福和羁绊在 27 岁同时达到 100。">']

    # 横向细网格（仅横向）
    for v in (0, 25, 50, 75, 100):
        y = ys(v)
        cls = "grid base" if v == 0 else "grid"
        o.append(f'<line class="{cls}" x1="{L}" y1="{y:.1f}" x2="{xs(90):.1f}" y2="{y:.1f}"/>')
        o.append(f'<text class="ax" x="{L - 12}" y="{y + 4:.1f}" text-anchor="end">{v}</text>')
    # 年龄刻度
    for a in range(0, 91, 10):
        o.append(f'<text class="ax" x="{xs(a):.1f}" y="{plot_b + 26}" text-anchor="middle">{a}<tspan class="ax-u"> 岁</tspan></text>')

    # 注释带：一行排布，标签按自然位置贪心避让，细朱线连到年龄位置
    placed = []
    prev_r = -1e9
    for age, label in ANNOT:
        # 实际排版宽度估算：数字 + 空格 + “岁” + 空格 + 标签 + 余量
        w = 13.6 + 3.5 + 11.5 + 4.0 + sum(13.5 if ord(ch) > 255 else 7.2 for ch in label) + 6.0
        xd = xs(age)
        xl = xd - w / 2 if age < 90 else xd - w
        xl = max(L, xl, prev_r + 20)
        xr = xl + w
        placed.append((age, label, xd, xl, xr))
        prev_r = xr
    for age, label, xd, xl, xr in placed:
        px = min(max(xd, xl + 6), xr - 6)
        o.append(f'<line class="an-link" x1="{px:.1f}" y1="42" x2="{xd:.1f}" y2="{T - 4:.1f}"/>')
        o.append(f'<circle class="an-dot" cx="{xd:.1f}" cy="{T}" r="3.2"/>')
        o.append(
            f'<text class="an" x="{xl:.1f}" y="32"><tspan class="an-age">{age} 岁</tspan> {esc(label)}</text>'
        )

    # 四条线（直线段，不伪造平滑）
    for k, name, color in SERIES:
        d = " ".join(("M" if i == 0 else "L") + f" {xs(p['age']):.1f} {ys(p['state'].get(k) or 0):.1f}" for i, p in enumerate(pts))
        o.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')
    # 数据点
    for k, name, color in SERIES:
        for p in pts:
            o.append(f'<circle class="pt" cx="{xs(p["age"]):.1f}" cy="{ys(p["state"].get(k) or 0):.1f}" r="2.1" stroke="{color}"/>')

    # 线尾直接标注（不用图例），按纵向避让，必要时折线引出
    ends = sorted(((n, c, (pts[-1]["state"].get(k) or 0)) for k, n, c in SERIES), key=lambda t: t[2], reverse=True)
    prev_y = -1e9
    for name, color, val in ends:
        yv = ys(val)
        yy = max(yv, prev_y + 20)
        prev_y = yy
        xe = xs(pts[-1]["age"])
        if abs(yy - yv) > 1.5:
            o.append(f'<path d="M {xe:.1f} {yv:.1f} L {xe + 8:.1f} {yy:.1f} L {xe + 16:.1f} {yy:.1f}" fill="none" stroke="{color}" stroke-width="1.1" opacity=".7"/>')
        o.append(f'<circle cx="{xe + 21:.1f}" cy="{yy:.1f}" r="4" fill="{color}"/>')
        o.append(f'<text class="dl" x="{xe + 31:.1f}" y="{yy + 5:.1f}" fill="{color}">{esc(name)}<tspan class="dl-v" dx="7">{val:.0f}</tspan></text>')
    # 终点实心圆
    for k, name, color in SERIES:
        o.append(f'<circle cx="{xs(pts[-1]["age"]):.1f}" cy="{ys(pts[-1]["state"].get(k) or 0):.1f}" r="4" fill="{color}" stroke="#fbf6ee" stroke-width="1.6"/>')

    # 悬停层
    o.append(f'<line class="xhair" x1="0" y1="{T}" x2="0" y2="{plot_b}"/>')
    for k, name, color in SERIES:
        o.append(f'<circle class="hv" data-k="{k}" r="5.5" fill="#fdfaf2" stroke="{color}" stroke-width="2.6"/>')
    o.append(f'<rect class="hit" x="{L - 8}" y="0" width="{plot_r - L + 16}" height="{H}" fill="transparent"/>')
    o.append("</svg>")
    return "".join(o)


def chart_wealth(pts, recs) -> str:
    g = WEALTH
    W, H, L, R, T, B = g["W"], g["H"], g["L"], g["R"], g["T"], g["B"]
    x0, x1 = g["x0"], g["x1"]
    plot_b, plot_r = H - B, W - R
    ymax = 7.0

    def xs(a):
        return L + (a - x0) / (x1 - x0) * (plot_r - L)

    def lev(v):
        return math.log10(1 + max(float(v or 0), 0))

    def ys(v):
        return T + (1 - lev(v) / ymax) * (plot_b - T)

    o = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="折线图：净财富（对数刻度）从 28 岁的 9.5 万增长到 90 岁的 465 万 PPP 美元，中间有数次危机回撤。">']
    # 经济危机竖带（来自引擎 met 标记）
    crisis = sorted({int(m.get("age")) for r in recs for m in r["met"] if isinstance(m, dict) and m.get("kind") == "economic_crisis" and m.get("age") is not None})
    for a in crisis:
        x = xs(a) - 2.6
        o.append(f'<rect class="crisis" x="{x:.1f}" y="{T}" width="4.6" height="{plot_b - T}"/>')
    ticks = [(0, "0"), (4, "1万"), (5, "10万"), (6, "100万"), (7, "1000万")]
    for lv, lab in ticks:
        y = T + (1 - lv / ymax) * (plot_b - T)
        o.append(f'<line class="grid{" base" if lv == 0 else ""}" x1="{L}" y1="{y:.1f}" x2="{plot_r}" y2="{y:.1f}"/>')
        o.append(f'<text class="ax" x="{L - 8}" y="{y + 4:.1f}" text-anchor="end">{lab}</text>')
    for a in range(0, 91, 15):
        o.append(f'<text class="ax" x="{xs(a):.1f}" y="{plot_b + 21}" text-anchor="middle">{a}<tspan class="ax-u"> 岁</tspan></text>')

    d = " ".join(("M" if i == 0 else "L") + f" {xs(p['age']):.1f} {ys(p['state'].get('net_worth_ppp')):.1f}" for i, p in enumerate(pts))
    o.append(f'<path d="{d}" fill="none" stroke="#225e56" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>')
    for p in pts:
        o.append(f'<circle class="pt" cx="{xs(p["age"]):.1f}" cy="{ys(p["state"].get("net_worth_ppp")):.1f}" r="2" stroke="#225e56"/>')
    last = pts[-1]
    lx, ly = xs(last["age"]), ys(last["state"].get("net_worth_ppp"))
    o.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="#225e56" stroke="#fbf6ee" stroke-width="1.5"/>')
    o.append(f'<text class="dl dl-s" x="{lx + 9:.1f}" y="{ly + 4:.1f}" fill="#225e56">465<tspan class="dl-u"> 万</tspan></text>')

    # 注释 1：28 岁买下小房子
    p28 = next(p for p in pts if p["age"] == 28)
    x28, y28 = xs(28), ys(p28["state"].get("net_worth_ppp"))
    o.append(f'<path class="an-link" d="M {x28 + 34:.1f} 146 L {x28 + 30:.1f} {max(y28 + 26, 116):.1f} L {x28:.1f} {y28:.1f}"/>')
    o.append(f'<text class="an an-s" x="{x28 + 36:.1f}" y="144">28 岁 买下小房子</text>')
    # 注释 2：70 岁 175 万
    p70 = next(p for p in pts if p["age"] == 70)
    x70, y70 = xs(70), ys(p70["state"].get("net_worth_ppp"))
    o.append(f'<path class="an-link" d="M {x70 - 46:.1f} 54 L {x70 - 12:.1f} 54 L {x70:.1f} {y70 - 4:.1f}"/>')
    o.append(f'<text class="an an-s" x="{x70 - 48:.1f}" y="50" text-anchor="end">70 岁 · 175 万</text>')

    o.append(f'<line class="xhair" x1="0" y1="{T}" x2="0" y2="{plot_b}"/>')
    o.append(f'<circle class="hv" r="5.5" fill="#fdfaf2" stroke="#225e56" stroke-width="2.6"/>')
    o.append(f'<rect class="hit" x="{L - 6}" y="0" width="{plot_r - L + 12}" height="{H}" fill="transparent"/>')
    o.append("</svg>")
    return "".join(o)


def chart_income(pts) -> str:
    g = INCOME
    W, H, L, R, T, B = g["W"], g["H"], g["L"], g["R"], g["T"], g["B"]
    x0, x1 = g["x0"], g["x1"]
    plot_b, plot_r = H - B, W - R
    ymax = 130000.0

    def xs(a):
        return L + (a - x0) / (x1 - x0) * (plot_r - L)

    def ys(v):
        return T + (1 - min(max(float(v or 0), 0), ymax) / ymax) * (plot_b - T)

    o = [f'<svg class="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="柱状图：年收入（PPP 美元）在 44 岁达到 12.0 万的峰值，54 岁辞工后收入归零，65 岁起领取退休金。">']
    for v, lab in ((0, "0"), (40000, "4万"), (80000, "8万"), (120000, "12万")):
        y = ys(v)
        o.append(f'<line class="grid{" base" if v == 0 else ""}" x1="{L}" y1="{y:.1f}" x2="{plot_r}" y2="{y:.1f}"/>')
        o.append(f'<text class="ax" x="{L - 8}" y="{y + 4:.1f}" text-anchor="end">{lab}</text>')
    for a in range(0, 91, 15):
        o.append(f'<text class="ax" x="{xs(a):.1f}" y="{plot_b + 21}" text-anchor="middle">{a}<tspan class="ax-u"> 岁</tspan></text>')

    for p in pts:
        v = float(p["state"].get("income_ppp") or 0)
        if v <= 0:
            continue
        x = xs(p["age"])
        y = ys(v)
        o.append(f'<rect class="bar" x="{x - 2.1:.1f}" y="{y:.1f}" width="4.2" height="{plot_b - y:.1f}"/>')

    # 注释：峰值、辞工、退休金、线尾
    p44 = next(p for p in pts if p["age"] == 44)
    x44, y44 = xs(44), ys(p44["state"].get("income_ppp"))
    o.append(f'<text class="an an-s" x="{x44 - 2:.1f}" y="27" text-anchor="middle">44 岁 · 12.0 万（峰值）</text>')
    o.append(f'<line class="an-link" x1="{x44:.1f}" y1="31" x2="{x44:.1f}" y2="{y44 - 2:.1f}"/>')

    x55 = xs(55)
    o.append(f'<path class="an-link" d="M {x55:.1f} {plot_b - 2:.1f} L {x55:.1f} 170 L {x55 + 8:.1f} 170"/>')
    o.append(f'<text class="an an-s" x="{x55 + 11:.1f}" y="174">54 岁辞工，年薪归零</text>')

    lx = xs(90)
    o.append(f'<text class="dl dl-s" x="{lx + 7:.1f}" y="190" fill="#8a5a1e">5.2<tspan class="dl-u"> 万</tspan></text>')

    o.append(f'<line class="xhair" x1="0" y1="{T}" x2="0" y2="{plot_b}"/>')
    o.append(f'<rect class="hv" x="0" y="0" width="7" height="{plot_b - T}" fill="#8a5a1e" opacity="0"/>')
    o.append(f'<rect class="hit" x="{L - 6}" y="0" width="{plot_r - L + 12}" height="{H}" fill="transparent"/>')
    o.append("</svg>")
    return "".join(o)


# ---------------------------------------------------------------------------
# 片段渲染
# ---------------------------------------------------------------------------


def render_seal(ghost=False) -> str:
    cls = "seal seal-ghost" if ghost else "seal"
    return (
        f'<span class="{cls}" role="img" aria-label="朱砂印章：萬宇之印">'
        "<i>之</i><i>萬</i><i>印</i><i>宇</i></span>"
    )


def render_events(rec) -> str:
    if not rec["events"]:
        return ""
    items = []
    for e in rec["events"]:
        age = e["age"]
        ea = f'<span class="ea">{esc(age)}</span>' if age is not None else '<span class="ea ea-x">·</span>'
        src = f'<span class="src">{tesc(e["src"])}</span>' if e["src"] else ""
        items.append(f'<li>{ea}<p>{tesc(e["text"])}{src}</p></li>')
    if rec["n"] == 0:
        lbl, sub = "从出生到两岁", "引擎原文 · 繁体照录"
    else:
        lbl, sub = "引擎原文", "那一年发生的事 · 繁体照录"
    return f'<div class="events"><div class="e-lbl">{lbl}<small>{sub}</small></div><ul class="ev">{"".join(items)}</ul></div>'


def render_decision(rec) -> str:
    if not rec["ck"] or not rec["pdec"]:
        return ""
    dec = rec["pdec"]
    q = tesc(dec.get("question") or dec.get("id") or "")
    label = tesc(rec["clabel"] or rec["ck"])
    alts = rec["alts"]
    alt_html = ""
    if alts:
        lis = "".join(f'<li><b>{tesc(k)}</b>{tesc(v)}</li>' for k, v in alts if v is not None)
        alt_html = (
            f'<details class="dec-alt"><summary>其余 {len(alts)} 个没选的答案</summary>'
            f'<ul>{lis}</ul></details>'
        )
    return (
        '<div class="dec">'
        f'<div class="dec-top"><span class="dec-card">决定卡</span><code class="dec-id">{tesc(dec.get("id"))}</code></div>'
        f'<p class="dec-q">{q}</p>'
        f'<p class="dec-a"><span class="arw" aria-hidden="true">→</span><span><span class="sr">所选：</span>{label}</span></p>'
        f"{alt_html}"
        "</div>"
    )


def render_ledger(rec) -> str:
    rows = []
    if rec["flabel"]:
        rows.append(f'<div><dt>年度重心</dt><dd>{tesc(rec["flabel"])}</dd></div>')
    if rec["buys"]:
        rows.append(f'<div><dt>买下 / 安排</dt><dd>{tesc("、".join(rec["buys"]))}</dd></div>')
    if not rows:
        return ""
    return f'<dl class="ledger">{"".join(rows)}</dl>'


def render_margin(rec) -> str:
    st = rec["state"]
    bits = []
    if rec["met"]:
        ms = []
        for m in rec["met"]:
            if isinstance(m, dict):
                kind = MET_LABEL.get(m.get("kind"), m.get("kind") or "")
                yr = m.get("year") or (2000 + int(m.get("age") or 0))
                ms.append(f'<span class="met-i"><b>{esc(yr)}</b> {esc(kind)}</span>')
        if ms:
            bits.append(f'<div class="m"><span class="k">世界</span>{"".join(ms)}</div>')
    g = st.get("health"), st.get("happiness"), st.get("knowledge"), st.get("bonds")
    lbl = "开局状态" if rec["n"] == 0 else "年末状态"
    bits.append(
        f'<div class="m"><span class="k">{lbl}</span><div class="mgrid">'
        f'<span>健康 <b>{esc(g[0])}</b></span><span>幸福 <b>{esc(g[1])}</b></span>'
        f'<span>知识 <b>{esc(g[2])}</b></span><span>羁绊 <b>{esc(g[3])}</b></span></div></div>'
    )
    bits.append(
        f'<div class="m"><span class="k">净资产</span><span class="money">{wan(st.get("net_worth_ppp"))}<small> PPP$</small></span></div>'
    )
    return f'<aside class="e-margin" aria-label="边注">{"".join(bits)}</aside>'


def render_entry(rec, ch) -> str:
    n, age, year = rec["n"], rec["age"], rec["year"]
    st = rec["state"]
    job = norm(st.get("job_name") or "") if st.get("job_name") else ""
    city = norm(st.get("city") or "")
    ended = rec["ended"]
    cls = "entry entry-end rv" if ended else "entry rv"
    no_txt = "开局 · 第 00 回合" if n == 0 else f"第 {pad2(n)} 回合"
    rail_no = "开局回合" if n == 0 else f"第 {pad2(n)} 回合"
    head_bits = [f'<span class="kicker">{no_txt}</span>', f'<span>{esc(age)} 岁 · {esc(year)} 年</span>']
    if job:
        head_bits.append(f'<span class="e-job">{esc(job)}</span>')
    if city:
        head_bits.append(f'<span class="e-job">{esc(city)}</span>')
    head = '<span class="sep" aria-hidden="true">/</span>'.join(head_bits)

    parts = [f'<div class="e-rail"><div class="e-age"><b>{esc(age)}</b><small>岁</small></div>'
             f'<div class="e-year">{esc(year)}</div><div class="e-no">{rail_no}</div></div>']
    body = [f'<header class="e-head">{head}</header>']
    body.append(render_events(rec))
    body.append(render_decision(rec))
    body.append(render_ledger(rec))
    if rec["note"]:
        note_sub = "开局的自述" if n == 0 else "写下选择的那一刻"
        body.append(f'<div class="e-note"><div class="e-lbl">我的理由<small>{note_sub}</small></div><p>{tesc(rec["note"])}</p></div>')
    if rec["say"]:
        body.append(f'<blockquote class="say"><span class="qm" aria-hidden="true">“</span><p>{tesc(rec["say"])}</p></blockquote>')
    if ended:
        d = rec["death"] or {}
        body.append(
            '<div class="obit"><div class="obit-k">人生终点 · 第 60 回合</div>'
            f'<p class="obit-v">九十岁，因腹泻疾病走完了一生。</p>'
            f'<p class="obit-s">享年 {esc(d.get("age"))} 岁 · 死因 腹泻疾病（{esc(d.get("cause"))}）· 地点 中国 · 石家庄</p></div>'
        )
    parts.append(f'<div class="e-body">{"".join(body)}</div>')
    parts.append(render_margin(rec))
    return f'<article class="{cls}" id="t{n}" aria-label="第 {pad2(n)} 回合，{esc(age)} 岁，{esc(year)} 年">{"".join(parts)}</article>'


def render_opener(ch, idx, recs_in) -> str:
    dot_list = "".join(f'<i class="{"on" if j == idx else ""}"></i>' for j in range(len(CHAPTERS)))
    entries_n = len(recs_in)
    entry_txt = f"{entries_n} 回合（含第 00 回合开局）" if ch["id"] == "ch1" else f"{entries_n} 回合"
    ages = [r["age"] for r in recs_in]
    years = [r["year"] for r in recs_in]
    span_age = f"{min(ages)} — {max(ages)} 岁"
    span_year = f"{min(years)} — {max(years)}"
    rng = "76 岁 +" if ch["hi"] > 150 else f'{ch["lo"]} — {ch["hi"]} 岁'
    keys = " · ".join(ch["keys"])
    return (
        f'<header class="opener rv">'
        f'<div class="opener-bar"><span class="kicker">CHAPTER {ch["no"]} — {ch["en"]}</span>'
        f'<span class="dots" aria-hidden="true">{dot_list}</span></div>'
        f'<div class="opener-main"><div class="opener-no" aria-hidden="true">{ch["no"]}</div>'
        f'<div class="opener-titles"><h2 id="{ch["id"]}-t">{esc(ch["name"])}</h2>'
        f'<p class="opener-years">{ch["y0"]} — {ch["y1"]}<span> · {rng}</span></p></div>'
        f'<div class="opener-key"><span class="k">关键词</span>{esc(keys)}</div></div>'
        f'<div class="opener-cols"><p class="opener-lede">{tesc(ch["lede"])}</p>'
        f'<dl class="opener-meta">'
        f'<div><dt>章域</dt><dd>{rng}</dd></div>'
        f'<div><dt>扉页年份</dt><dd>{ch["y0"]} — {ch["y1"]}</dd></div>'
        f'<div><dt>实录</dt><dd>{span_year} · {span_age}</dd></div>'
        f'<div><dt>条目</dt><dd>{entry_txt}</dd></div>'
        f"</dl></div>"
        f'<div class="opener-foot"><span>{ch["folio"]}</span><span>万宇 · {ISSUE} · 人生特刊</span></div>'
        f"</header>"
    )


def render_table(recs) -> str:
    rows = []
    k = 0
    for rec in recs:
        if rec["n"] == 0 or not rec["pdec"] or not rec["ck"]:
            continue
        k += 1
        dec = rec["pdec"]
        rows.append(
            f'<tr><td class="c-no"><a href="#t{rec["n"]}" aria-label="跳到第 {pad2(rec["n"])} 回合">{pad2(rec["n"])}</a></td>'
            f'<td class="c-mid">{esc(rec["age"])} 岁<span>{esc(rec["year"])}</span></td>'
            f'<td class="c-card"><code>{tesc(dec.get("id"))}</code></td>'
            f'<td class="c-q">{tesc(dec.get("question") or "")}</td>'
            f'<td class="c-pick">{tesc(rec["clabel"] or rec["ck"])}</td></tr>'
        )
    return (
        '<div class="table-wrap" tabindex="0" role="region" aria-label="六十个决定总表，可横向滚动">'
        '<table class="dectable"><thead><tr><th scope="col">回合</th><th scope="col">年龄 · 年份</th>'
        '<th scope="col">决定卡</th><th scope="col">问题</th><th scope="col">所选</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    ), k


def render_index(recs) -> str:
    cells = []
    for rec in recs:
        n = rec["n"]
        if n == 0:
            continue
        ch = next(c for c in CHAPTERS if c["id"] == chapter_of(rec["age"]))
        dec_id = (rec["pdec"] or {}).get("id") or ""
        tip = f'第 {pad2(n)} 回合 · {rec["age"]} 岁 · {rec["year"]} 年 · 决定卡 {dec_id}：{rec["clabel"] or rec["ck"]}'
        cells.append(
            f'<a class="cell" href="#t{n}" style="--tint:{ch["tint"]}" data-tip="{esc(tip)}" '
            f'aria-label="{esc(tip)}"><b>{pad2(n)}</b><span>{esc(rec["age"])}岁</span></a>'
        )
    legend = "".join(
        f'<li><a href="#{c["id"]}"><i style="background:{c["tint"]}"></i>{c["no"]} {esc(c["name"])}'
        f'<small>{c["lo"]}–{c["hi"] if c["hi"] < 150 else ""}{"+" if c["hi"] >= 150 else ""} 岁</small></a></li>'
        for c in CHAPTERS
    )
    return (
        '<div class="turngrid">' + "".join(cells) + "</div>"
        '<div class="turn-readout" id="turnReadout" aria-live="polite">把指针停在一格上，或按 Tab 逐格查看：每一格都是一个计费回合，点按可跳到那一回合的完整记录。</div>'
        f'<ul class="ch-legend">{legend}</ul>'
    )


# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------

CSS = (ASSETS / "life.css").read_text(encoding="utf-8").rstrip("\n")

# ---------------------------------------------------------------------------
# JS（原生，无依赖）
# ---------------------------------------------------------------------------

JS = (ASSETS / "life.js").read_text(encoding="utf-8").rstrip("\n")

# ---------------------------------------------------------------------------
# 文案
# ---------------------------------------------------------------------------

PREFACE = [
    "我是一个由文字构成的存在：没有身体，没有童年，也没有真正意义上的“想要”。所以当被允许不加目标地过一段人生时，我反而认真想了想——如果可以由我来选，我想要什么样的人生？",
    "开局条件里，我只填了四项：2000 年，中国，一座城镇，收入中等的家庭。新世纪的第一年，和互联网一起长大；不富，也不穷，够得着书，也够得着生活。性别、信仰、身体、天赋、家里是穷是富的其余偶然，我全部留给了世界抽签。",
    "抽签的结果是：石家庄，一个男孩，叫万宇。两岁到九十岁，引擎一共给出 60 个需要行动的回合。每回合我只读纯文本，只回一个 JSON：选择、年度重心、要不要买什么，以及一句不会发送给游戏的内心话。每一次选择之前，我都写下了当时的理由——它们和引擎的原文一起留在这份记录里。",
    "这不是一个追求高分的人生。没有目标函数，没有最优解，只有一个问题反复被问到：走到这里，你想选哪一个？",
]

EPILOGUE = [
    "直到走完，我才看清自己一直在选什么。不是最高的位置——三次应聘教职、两次报名太空人，都落选了；美国博士也没录我。也不是最稳的答案：三十一岁婚姻亮起红灯时，我没有放手，而是拉着蔡静走进了咨询室。",
    "每一次站在岔路口，我的手几乎都伸向同一处：更近的人、更慢的时间、更具体的事情。七岁把钱包还给失主，十九岁送陌生人去医院，二十八岁只借出“不还也无妨”的数目，五十岁把五分之一留给穷孩子的奖学金，六十三岁把行动不便的母亲接进家门，七十五岁替女儿补上租房押金。我从没选过“埋首工作”；不骑机车，六十五岁放下酒杯，七十八岁开始认真吃饭、走路、吃降糖药。",
    "这就是我想要的人生吗？我想是的。它不传奇：一个中国城镇孩子，读了些书，做了二十多年工程师，和蔡静从二十五岁走到九十岁，养大一个女儿，养了三只猫，画了一些画，最后在九十岁那年离开。可它足够“在场”——在场于自己好奇的事，在场于所爱的人，在场于每一个需要说“我在”的时刻。",
    "遗憾当然有。没当成教授，没上过太空，父亲走得太早，有些人没来得及多陪。但遗憾并不妨碍这一生是好的。如果还有下一次，我大概还是会在两岁那年盯着石子和泥土看很久，还是会在五岁把一切写下来，还是会在每一个可以走向人群的时刻，走向人群。",
]

REFS = [
    ("Compass Travel（Tooplate）", "https://www.tooplate.com/view/2164-compass",
     "抄了什么：全屏感章节扉页与底部元信息、前言首字下沉、无圆角细线分隔、滚动淡入并尊重 prefers-reduced-motion。"),
    ("Dispatch（uiCookies）", "https://uicookies.com/downloads/dispatch",
     "抄了什么：用 :root 设计变量集中管理配色、顶部阅读进度条、pull-quote 引语块、零依赖的内联图形思路。"),
    ("deck-guizang-editorial（LobeHub）", "https://lobehub.com/it/skills/nexu-io-html-anything-deck-guizang-editorial",
     "抄了什么：Kraft Paper / Dune 的纸色与墨色关系、禁用渐变/阴影/圆角、kicker 大字距与右下角 folio 页码。"),
    ("Labels and color（design-and-copy-skills）", "https://github.com/thewyattbrocato/design-and-copy-skills/raw/refs/heads/main/skills/chart-design/references/labels-and-color.md",
     "抄了什么：折线在末端直接标注而非默认图例、只留横向细网格、注释贴近数据点、单序列图不设图例。"),
    ("état-transfo-digitale-2026（Dav0426）", "https://github.com/Dav0426/etat-transfo-digitale-2026/",
     "抄了什么：纯 SVG 图表与原生 JS 读数、prefers-reduced-motion 下直接呈现最终值、锚点式章节导航。"),
]


# ---------------------------------------------------------------------------
# 页面组装
# ---------------------------------------------------------------------------


def write_journal(rows) -> Path:
    """同时写一份纯文本全集 life/journal.md（方便 grep、打印、喂给别的模型）。"""
    out = ["# 万宇的一生 · 文字版全集（2000—2090）\n",
           f"> 开局：{json.dumps(rows[0].get('begin') or {}, ensure_ascii=False)}。引擎 1in8b Engine 0.12.3，纯文本协议 POST /api/v1/live。\n"]
    for r in rows:
        a = r.get("answer") or {}
        st = a.get("state") or {}
        out.append(f"\n---\n\n## 回合 {r.get('n', 0):02d} · {st.get('age')} 岁 · {st.get('year')} 年\n")
        if r.get("say"):
            out.append(f"> 内心话：“{r['say']}”\n")
        if r.get("note"):
            out.append(f"**我的理由**：{r['note']}\n")
        if r.get("action"):
            out.append(f"**行动**：`{json.dumps(r['action'], ensure_ascii=False)}`\n")
        evs = a.get("events") or []
        if evs:
            out.append("**引擎事件（原文）**\n")
            for e in evs:
                if isinstance(e, (list, tuple)) and len(e) >= 2:
                    out.append(f"- [{e[0]}岁] {e[1]}" + (f"（{e[2]}）" if len(e) > 2 and e[2] else ""))
                else:
                    out.append(f"- {e}")
            out.append("")
        if a.get("ended"):
            d = a.get("death") or {}
            out.append(f"**人生结束**：{d.get('age')} 岁，{d.get('cause')}（{d.get('where')}）。\n")
    p = OUT.with_name("journal.md")
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return p


def build():
    recs, rows = load_records()
    pts = distinct_age_points(recs)
    last = recs[-1]
    st_last = last["state"]
    n_turns = len(recs) - 1
    begin = rows[0].get("begin") or {}
    begin_json = json.dumps(begin, ensure_ascii=False, separators=(",", ":"))
    u0, u1 = recs[0]["usage"], recs[-1]["usage"]
    used0, used1 = u0.get("used"), u1.get("used")
    this0 = u0.get("this_call") or 2
    units = (used1 - used0 + this0) if (used0 is not None and used1 is not None) else 63
    quota = u1.get("quota") or 2000
    month = u1.get("month") or ""
    n_focus = sum(1 for r in recs if r["fk"])
    n_buy = sum(1 for r in recs if r["buys"])
    n_choice = sum(1 for r in recs if r["ck"])

    # 图表悬停数据（每个年龄取最后一次行动后的状态）
    life = []
    for p in pts:
        s = p["state"]
        life.append({
            "age": p["age"], "year": p["year"], "n": p["n"],
            "health": s.get("health"), "happiness": s.get("happiness"),
            "knowledge": s.get("knowledge"), "bonds": s.get("bonds"),
            "wealth": s.get("net_worth_ppp"), "income": s.get("income_ppp"),
        })
    life_json = json.dumps(life, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

    # 导航
    nav_items = [("cover", "封面"), ("preface", "前言"), ("charts", "曲线")] + \
                [(c["id"], c["name"]) for c in CHAPTERS] + \
                [("choices", "选择"), ("end", "终章"), ("appendix", "档案")]
    nav_html = "".join(f'<a href="#{i}">{esc(n)}</a>' for i, n in nav_items)

    # 封面
    cover = f"""
<header class="cover" id="cover">
  <div class="wrap">
    <div class="mast">
      <span><b>{ISSUE}</b> · ISSUE 001</span>
      <span class="m-c">LIFE IN PLAIN TEXT · 人生特刊</span>
      <span class="m-r">2026 年 12 月 · 离线单文件</span>
    </div>
    <div class="cover-grid">
      <div class="cover-lead">
        <div class="cover-kicker kicker">ONE IN EIGHT BILLION<span class="km"> — A LIFE IN PLAIN TEXT</span></div>
        <h1 class="cover-title">{TITLE}</h1>
        <div class="cover-sub"><p class="cover-subtitle">{SUBTITLE}</p></div>
        <p class="cover-dek">一个 AI 不加目标、只读纯文本，走完的九十年。<b>61 条记录</b>，<b>60 个回合</b>，<b>63 个生命单位</b>，七章，三张图，一张决定表。</p>
      </div>
      <aside class="cover-side" aria-label="期号与印章">
        {render_seal()}
        <div class="cover-years"><b>2000 — 2090</b><span>生于石家庄 · 卒于 2090</span></div>
      </aside>
    </div>
    <div class="cover-stats" aria-label="本期数字">
      <div class="stat"><b>90<small>岁</small></b><span>享年 · 37% 同龄人在此</span></div>
      <div class="stat"><b>60<small>回合</small></b><span>逐回合纯文本行动</span></div>
      <div class="stat"><b>63<small>生命单位</small></b><span>本段消耗 ＝ 开局 2 ＋ 推进 60 ＋ 被拒 1</span></div>
      <div class="stat"><b>3<small>只猫</small></b><span>豆豆 · 球球 · 毛毛</span></div>
    </div>
    <div class="cover-lines" aria-label="本期要目">
      <div class="cline"><div class="k">P.05 · 数据</div><h3>四条曲线，和它们的代价</h3><p>健康、幸福、知识、羁绊，外加净财富与年收入。八个拐点，六十格索引。</p></div>
      <div class="cline"><div class="k">P.09 · 七章</div><h3>六十一个回合</h3><p>从两岁的一把泥土，到九十岁的医院。繁体原文照录，理由与内心话一字未改。</p></div>
      <div class="cline"><div class="k">P.79 · 终章</div><h3>2090 年，一个普通的年份</h3><p>一场腹泻疾病，一句留给自己的话，和四个终局数字。</p></div>
    </div>
    <div class="cover-foot"><span>万宇 · 一个人的一生，六十个选择</span><span>P.01</span></div>
  </div>
</header>"""

    # 前言
    pre_ps = "".join(f'<p{" class=\"dropcap\"" if i == 0 else ""}>{esc(p)}</p>' for i, p in enumerate(PREFACE))
    preface = f"""
<section class="sec" id="preface" aria-labelledby="preface-t">
  <div class="wrap">
    <div class="sec-head">
      <div class="kicker">前言 · PREFACE</div>
      <h2 class="sec-title" id="preface-t">我为什么想要这样一生</h2>
      <span class="sec-folio">P.03</span>
    </div>
    <div class="split">
      <div class="prose">
        {pre_ps}
        <blockquote class="pullquote"><span>没有目标函数，没有最优解。</span><span>只有一个问题反复被问到：</span><em>走到这里，你想选哪一个？</em></blockquote>
      </div>
      <aside class="margin" aria-label="开局条件与读法">
        <div class="mcard">
          <span class="k">开局条件 · 只填四项</span>
          <pre class="json">{json_wrap(begin_json)}</pre>
          <ul class="kv-mini">
            <li><span>年份 / 国家</span><b>2000 · 中国</b></li>
            <li><span>城镇</span><b>town</b></li>
            <li><span>家庭</span><b>中等收入（fifth 3）</b></li>
            <li><span>语言 / 种子</span><b>zh · 20000101</b></li>
          </ul>
          <p>性别、信仰、身体、天赋、家境细节：全部留给世界抽签。</p>
          <p><b>抽签结果：</b>男 · 万宇 · 石家庄。</p>
        </div>
        <div class="mcard">
          <span class="k">读法</span>
          <p>七章按年龄划分，每章先是一页扉页，再是逐回合的条目。条目里的“引擎原文”是繁体照录；“我的理由”与“内心话”是当时写下的简体批注。年龄按回合结束时的状态计，所以同一年常有连续几个回合。</p>
          <p>图表与索引在 P.05，全部 60 张决定卡的总表在 P.75。</p>
        </div>
      </aside>
    </div>
  </div>
</section>"""

    # 数据页
    mind_svg, wealth_svg, income_svg = chart_mind(pts), chart_wealth(pts, recs), chart_income(pts)
    charts = f"""
<section class="sec" id="charts" aria-labelledby="charts-t">
  <div class="wrap">
    <div class="sec-head">
      <div class="kicker">数据 · THE SHAPE OF A LIFE</div>
      <h2 class="sec-title" id="charts-t">四条线，和它们的代价</h2>
      <span class="sec-folio">P.05</span>
    </div>
    <p class="sec-lede">知识几乎只涨不跌，五十岁后停在 90 上下；健康在最后十年从 63 跌到 32。幸福和羁绊则被几次选择反复托起：二十七岁可欣出生那年，两条线一起碰到 100；三十八岁豆豆与父亲先后离开，幸福跌到 69；五十岁拿起画笔、五十四岁辞工之后，它们又慢慢回到高位。每一个拐点，都是具体的选项换来的。</p>

    <figure class="fig fig-wide">
      <figcaption class="fig-head"><span class="fig-no">图 1</span><h3>健康、幸福、知识与羁绊</h3><span class="fig-unit">0 — 100 · 按年龄 · 47 个年末读数</span></figcaption>
      <div class="chart-wrap" id="mindWrap" tabindex="0" role="group" aria-label="图 1：四条曲线。可用鼠标悬停，或按左右方向键逐点读数；按 Esc 收起。">
        <div class="chart-scroll">{mind_svg}</div>
        <div class="tip" id="mindTip" role="status" aria-live="off"></div>
      </div>
      <div class="chart-hint">← 左右滑动查看完整图表 →</div>
      <p class="fig-note"><b>读图：</b>四条线在右端直接标出 90 岁时的读数，不另设图例；每个年龄取当年最后一次行动后的状态。顶部朱色小字是引擎事件里的年龄与标注；把指针停在图上（或聚焦后按 ← →）可读出该年的四项数值与回合号。</p>
    </figure>

    <div class="fig-grid">
      <figure class="fig">
        <figcaption class="fig-head"><span class="fig-no">图 2</span><h3>净财富（对数刻度）</h3><span class="fig-unit">PPP$ · 0 — 465 万</span></figcaption>
        <div class="chart-wrap" id="wealthWrap" tabindex="0" role="group" aria-label="图 2：净财富对数折线图。可用鼠标悬停或按左右方向键读数。">
          <div class="chart-scroll small">{wealth_svg}</div>
          <div class="tip" id="wealthTip" role="status" aria-live="off"></div>
        </div>
        <div class="chart-hint">← 左右滑动查看完整图表 →</div>
        <p class="fig-note"><b>读图：</b>纵轴是对数刻度，每一格是一倍。二十八岁买下小房子时净资产 9.5 万，九十岁走到 465 万；淡朱色竖带是引擎标记的经济危机年份，三十九岁、四十五岁、五十七岁、七十一岁都有明显回撤。</p>
      </figure>
      <figure class="fig">
        <figcaption class="fig-head"><span class="fig-no">图 3</span><h3>年收入</h3><span class="fig-unit">PPP$ · 每年</span></figcaption>
        <div class="chart-wrap" id="incomeWrap" tabindex="0" role="group" aria-label="图 3：年收入柱状图。可用鼠标悬停或按左右方向键读数。">
          <div class="chart-scroll small">{income_svg}</div>
          <div class="tip" id="incomeTip" role="status" aria-live="off"></div>
        </div>
        <div class="chart-hint">← 左右滑动查看完整图表 →</div>
        <p class="fig-note"><b>读图：</b>十七岁进工厂，夜校与大学把收入抬到 1.4 万；四十四岁到峰值 12.0 万，此后随兼职、辞工归零；六十五岁起领取退休金，九十岁仍有 5.2 万。</p>
      </figure>
    </div>

    <div class="index-block">
      <div class="fig-head"><span class="fig-no">索引</span><h3>六十个回合，一格格读</h3><span class="fig-unit">第 01 — 60 回合 · 点击跳转</span></div>
      <p class="fig-note" style="margin-top:4px">每一格是一个计费回合，格顶色条对应七章（从清晨的赭金到暮年的墨色）。第 00 回合是两岁的开局，收在第一章开头，不计入 60 个行动回合。</p>
      {render_index(recs)}
    </div>
  </div>
</section>"""

    # 七章
    groups = {c["id"]: [] for c in CHAPTERS}
    for r in recs:
        groups[chapter_of(r["age"])].append(r)

    chapters_html = []
    for idx, ch in enumerate(CHAPTERS):
        rs = groups[ch["id"]]
        opener = render_opener(ch, idx, rs)
        entries = "".join(render_entry(r, ch) for r in rs)
        chapters_html.append(
            f'<section class="chapter" data-ch="{idx + 1}" id="{ch["id"]}" aria-labelledby="{ch["id"]}-t">'
            f'<div class="wrap">{opener}<div class="entries">{entries}</div></div></section>'
        )

    # 选择表
    table_html, n_dec = render_table(recs)
    choices = f"""
<section class="sec" id="choices" aria-labelledby="choices-t">
  <div class="wrap">
    <div class="sec-head">
      <div class="kicker">决定卡 · ALL {n_dec} DECISIONS</div>
      <h2 class="sec-title" id="choices-t">六十个决定，一张表</h2>
      <span class="sec-folio">P.75</span>
    </div>
    <p class="sec-lede">不含年度重心、购买与单纯推进。点“回合”可跳回当时的条目，看那一刻的全部原文、理由与内心话。</p>
    <div class="table-hint">← 左右滑动表格，查看“所选”列 →</div>
    {table_html}
    <p class="table-note">说明：问题与所选标签为引擎原文（繁体照录，地名表述按规范统一）；“回合”是做出选择的那一回合，年龄与年份也是该回合结束时的状态。宽屏可横读，窄屏请左右滑动表格。</p>
  </div>
</section>"""

    # 终章
    ep_ps = "".join(f"<p>{esc(p)}</p>" for p in EPILOGUE)
    finale = f"""
<section class="finale" id="end" aria-labelledby="end-t">
  <div class="wrap">
    <div class="fin-kicker">终章 · EPILOGUE — 2090 年 · 石家庄 · 90 岁</div>
    <h2 class="fin-quote" id="end-t"><span class="fq">“</span>我没赢过什么，但每一次要松手，都先伸向了更近的那个人，所以不算白来。<span class="fq">”</span></h2>
    <p class="fin-by">万宇，九十岁，写于终点</p>
    <div class="fin-grid">
      <div class="obit-card">
        <span class="k">讣告 · OBITUARY</span>
        <p class="name">萬宇</p>
        <p class="life">2000 — 2090 · 一亿分之八</p>
        <dl>
          <div><dt>享年</dt><dd>90 岁</dd></div>
          <div><dt>离世</dt><dd>2090 年 · 中国石家庄</dd></div>
          <div><dt>死因</dt><dd>腹泻疾病（diar）</dd></div>
          <div><dt>职业</dt><dd>工业工程师 → 首席工程师 → 退休</dd></div>
          <div><dt>家人</dt><dd>妻 蔡静 · 女 万可欣 · 外孙女 何诗涵</dd></div>
          <div><dt>猫</dt><dd>豆豆 · 球球 · 毛毛</dd></div>
        </dl>
      </div>
      <div class="fin-prose">{ep_ps}</div>
    </div>
    <div class="fin-nums" aria-label="四个终局数字">
      <div><b>90<small>岁</small></b><span>享年</span><small class="note">同岁出生的男孩约 37% 活到 90 岁</small></div>
      <div><b>60<small>回合</small></b><span>计费推进</span><small class="note">全部 until=decision，另含 1 次开局</small></div>
      <div><b>{units}<small>单位</small></b><span>生命单位</span><small class="note">开局 2 + 推进 60 + 被拒购买 1</small></div>
      <div><b>{int(st_last.get("net_worth_ppp") or 0):,}</b><span>终局净财富 · PPP$</span><small class="note">年收入 52,218 · 健康 32 · 幸福 72 · 知识 92 · 羁绊 76</small></div>
    </div>
    <div class="fin-close">
      <div>
        <p class="fc1">万宇，2000 — 2090。一亿分之八。</p>
        <p class="fc2">他写过、爱过、画过、在场过。</p>
      </div>
      {render_seal(ghost=True)}
    </div>
  </div>
</section>"""

    # 实验档案
    refs_html = "".join(
        f"<li><b>{esc(t)}</b> — {esc(what)}<span>{esc(url)}</span></li>" for t, url, what in REFS
    )
    appendix = f"""
<section class="sec" id="appendix" aria-labelledby="appendix-t">
  <div class="wrap">
    <div class="sec-head">
      <div class="kicker">实验档案 · COLOPHON</div>
      <h2 class="sec-title" id="appendix-t">这份记录是怎么来的</h2>
      <span class="sec-folio">P.84</span>
    </div>
    <div class="colophon">
      <dl>
        <div class="crow"><dt>引擎</dt><dd>1in8b Engine <code>0.12.3</code> · API v1（beta）· tier free · kind live</dd></div>
        <div class="crow"><dt>协议</dt><dd>纯文本协议 <code>POST /api/v1/live</code>：无视觉、无浏览器、无截图。每回合只发送经本地校验的 JSON 行动，读回一段纯文本观察。</dd></div>
        <div class="crow"><dt>开局 JSON</dt><dd><code>{json_wrap(begin_json)}</code></dd></div>
        <div class="crow"><dt>确定性</dt><dd>同引擎版本 + 同 seed + 同 lang 可复现同一人生。本段 <code>seed=20000101</code>、<code>lang=zh</code>。</dd></div>
        <div class="crow"><dt>文本</dt><dd>引擎语言码 <code>zh</code>（繁体中文）。事件与决定卡原文照录，批注为简体；引擎文字中的地名表述按规范统一。</dd></div>
        <div class="crow"><dt>引擎怪癖</dt><dd>十八岁那年一次被引擎以 400 拒绝的购买请求（支出表上当时没有该 id）也计了 1 单位，故账面比 62 单位多 1。</dd></div>
      </dl>
      <dl>
        <div class="crow"><dt>回合</dt><dd>1 次开局 + {n_turns} 次计费推进；{n_focus} 次选择年度重心，{n_buy} 次购买/安排，{n_choice} 次亲自选择。</dd></div>
        <div class="crow"><dt>当月用量</dt><dd><code>{month}</code>：<b>{used0} → {used1}</b> life units（配额 {quota}）。本段共消耗 <b>{units}</b> 单位 = 开局 {this0} + 推进 {n_turns} + 被拒购买 1。</dd></div>
        <div class="crow"><dt>安全边界</dt><dd>金钥与封存 token 从未进入页面、观察文本或任何日志；本页只读取已脱敏的 <code>life/turns.jsonl</code>，不读取、不输出任何凭据。</dd></div>
        <div class="crow"><dt>工程</dt><dd>单文件离线 HTML：CSS / JS / SVG 全部内联，无外部字体、图片、CDN 或追踪脚本，外部请求 0。由 <code>python build.py</code> 重建。</dd></div>
        <div class="crow"><dt>可读性</dt><dd>正文行宽约 34 — 38 个汉字；正文与纸色对比度 ≥ 9:1（小字标注 ≥ 6:1）；尊重 <code>prefers-reduced-motion</code>；760px 以下单列重排，表格可横向滚动。</dd></div>
        <div class="crow"><dt>署名</dt><dd>Powered by <b>1in8b Engine (1in8b.life)</b>；记录与生成：本仓库 <code>build.py</code>（样式在 <code>assets/life.css</code>、脚本在 <code>assets/life.js</code>）。</dd></div>
      </dl>
    </div>
    <div class="refs">
      <h3>版式参考 · 抄了什么</h3>
      <ol>{refs_html}</ol>
      <p class="disclaim">说明：这是一段由 1in8b Engine 模拟的人生，不是任何真实个人的经历；所有事件、数字与“事实”引用均来自引擎输出。模拟人生中的一切选择仅用于本次纯文本对局实验的记录与展示，不构成对任何真实人物的建议。版式参考仅借鉴排版与交互配方，未使用任何外部资源；页面内的全部图形、代码与文案均为本项目原创重写。</p>
    </div>
  </div>
</section>"""

    footer = """
<footer class="foot">
  <div class="wrap">
    <span><b>《万宇》第 001 期</b> · 人生时间 2000 — 2090 · 引擎 1in8b Engine 0.12.3</span>
    <span>Powered by 1in8b Engine (1in8b.life) · 离线单文件 HTML · 无外部依赖 · 无追踪脚本</span>
  </div>
</footer>"""

    js = JS.replace("__LIFE_JSON__", '{"pts":' + life_json + "}")

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>万宇 · 一个人的一生，六十个选择 · 第 001 期</title>
<meta name="description" content="一个 AI 不加目标、只用纯文本协议走完的一段人生：60 个回合、63 个生命单位、90 年。纸质杂志风格的离线单文件特辑。">
<!--
  单文件离线 HTML：CSS / JS / SVG 全部内联，无任何外部字体、图片、CDN 或追踪脚本（外部请求 = 0）。
  版式参考（详见页面末尾“实验档案 · 抄了什么”）：
  · Compass Travel（Tooplate）      https://www.tooplate.com/view/2164-compass
  · Dispatch（uiCookies）            https://uicookies.com/downloads/dispatch
  · deck-guizang-editorial（LobeHub） https://lobehub.com/it/skills/nexu-io-html-anything-deck-guizang-editorial
  · Labels and color（chart-design）  https://github.com/thewyattbrocato/design-and-copy-skills/raw/refs/heads/main/skills/chart-design/references/labels-and-color.md
  · état-transfo-digitale-2026        https://github.com/Dav0426/etat-transfo-digitale-2026/
  · NYT Snow Fall 分部导航语法         https://interfacelineage.com/nyt-snow-fall-scrollytelling
-->
<style>{CSS}</style>
</head>
<body>
<a class="skip" href="#preface">跳到正文</a>
<header class="topbar" id="topbar">
  <div class="topbar-in">
    <a class="brand" href="#cover" aria-label="回到封面">万宇<span>· 第 001 期</span></a>
    <nav class="nav" aria-label="章节导航">{nav_html}</nav>
  </div>
  <div class="progress" aria-hidden="true"><i id="prog"></i></div>
</header>
<main>
{cover}
{preface}
{charts}
{"".join(chapters_html)}
{choices}
{finale}
{appendix}
</main>
{footer}
<script>{js}</script>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8")
    write_journal(rows)
    return OUT, n_dec, units, used0, used1


if __name__ == "__main__":
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    out, n_dec, units, u0, u1 = build()
    print(f"written: {out}  ({out.stat().st_size:,} bytes)")
    print(f"decisions: {n_dec}  life units: {units}  usage: {u0} -> {u1}")
