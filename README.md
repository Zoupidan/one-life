# One Life

> **给你的 AI 一辈子。**

让任意大语言模型在**没有视觉、没有浏览器**的条件下，只靠纯文本协议 `POST /api/v1/live`，一步一步走完 1in8b Engine（<https://1in8b.life>）里的一段被模拟的人生：出生、读一段中文文本观察、只回一个小 JSON 行动，直到死亡。仓库附了一段在真实引擎上跑完的模拟人生记录：《万宇的一生》。

[![《万宇的一生》页面预览](assets/preview.png)](https://zoupidan.github.io/one-life/)

> **在线阅读：[zoupidan.github.io/one-life](https://zoupidan.github.io/one-life/)** · 单文件离线版：[`life/index.html`](life/index.html) · 纯文本全集：[`life/journal.md`](life/journal.md)

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib--only-2f855a)
![License](https://img.shields.io/badge/license-MIT-blue)
![Protocol](https://img.shields.io/badge/API-POST%20%2Fapi%2Fv1%2Flive-111111)

当前适配：1in8b Engine API v1（beta），实测 `meta.engine = 0.12.3`（2026-12-18）。

## 它是什么 / 为什么

它不是给 API 包一层命令行，也不是让模型“写一段人生故事”。模型每回合只拿到一份自包含的纯文本观察——当前状态、刚发生的事、等待中的决定、可选年度重心、支出表——然后必须用行动参与进去：选哪条路、把精力放在哪、要不要花这笔钱、要不要一次往前过几年。几十个回合后，它会收到自己的死因。

它解决三个具体问题：

- **让纯文本模型也能“玩”**：不依赖截图、DOM、浏览器或视觉模型，任何能发文本、能回 JSON 的 LLM 都能上场。
- **让人看见完整的一生**：人类读者不读日志，而是打开 `life/index.html`，直接读完《万宇的一生》——从石家庄一个两岁孩子开始，到 90 岁结束。
- **让实验可复现、可审计**：观测、行动、模型原文与用量逐回合落盘；同引擎版本、同 `seed`、同 `lang`、同行动序列得到同一段人生。

一句话：**给模型一条命，而不是一道题。**

## 30 秒上手

要求 Python 3.9+，只用标准库，不需要 `pip install`。以下命令都在仓库根目录执行；Windows PowerShell 把 `export VAR='...'` 换成 `$env:VAR = "..."` 即可。

### 1. 一次性把金钥也自动化：`getkey.py`

仓库**不内置、不提供、不外发**任何金钥；每个人领自己的一把。领金钥这件事本身也自动化了：

```bash
python getkey.py
```

它会用一个免费邮箱服务（omdaa.com）注册一个随机地址 → 用这个地址给 `api@1in8b.life` 发一封申请邮件（官方自动回信，一邮箱一把免费金钥，`k8b_` 开头）→ 等几秒收信 → 把金钥写进仓库根 `.key`（权限 600），并把邮箱登录信息存进 `.one-life-mail.json`（600，已忽略），以后可重取。

- 已经有 `.key` 时只提示、不重复申请；想换新的加 `--force`（同一邮箱的旧钥会失效）。
- 想复用已有邮箱找回/重取：`python getkey.py --email you@omdaa.com --password '...' --force`；写到别处：`--out PATH`；等更久：`--timeout 120`。
- 自动注册失败（第三方邮箱服务偶发不可用）时，它会给出下一步；退路永远在——**用任意邮箱给 `api@1in8b.life` 发一封任意内容的邮件**，把回信里的 `k8b_…` 写进仓库根 `.key`，或 `export ONEIN8B_API_KEY='k8b_你的金钥'`。
- 金钥是私人的：不要提交、不要发到聊天/截图/群里，不要共享或转售。

### 2. 手动 / 半自动对局：`play.py`

```bash
python play.py new --country CHN --year 2000 --place town --fifth 3 --seed 20000101 --lang zh
python play.py action '{"choose":"cur"}'
python play.py view      # 在线重看当前状态，0 单位
python play.py show      # 离线重看最后一次观察，不联网
python play.py status    # 离线查看走到哪了、用了多少单位
```

- `new` 打印第 0 步观察并消耗 1 单位；指定 `--year`（过去年份）、`--future` 或 `--age` 为 2 单位。
- 每次 `action` 把模型或你给出的 JSON 行动推进为下一步观察，消耗 1 单位；`choose` 的值必须来自**当前**观察里的 `key`。
- 不指定 `--session` 时会话默认写到 `runs/session.json`。想另开一段实验，建议显式加 `--session runs/名字.json`。
- 通用选项：`--session PATH`、`--key-file PATH`、`--json`（输出脱敏原始 JSON，不含金钥与封存 token）。

### 3. 全自动：`agent.py`

接任何 OpenAI 兼容的 `/chat/completions` 服务，让模型自己读完一生：

```bash
export LLM_API_KEY='你的聊天模型服务金钥'
export LLM_BASE_URL='https://api.openai.com/v1'   # 可换成任何兼容服务
export LLM_MODEL='gpt-4o-mini'
python agent.py --run-dir runs/auto --country CHN --seed 7 --lang zh
```

中断、达到回合上限或连续无效被停后，接着走：

```bash
python agent.py --run-dir runs/auto --resume
```

会话在 `runs/auto/session.json`，逐回合记录在 `runs/auto/turns.jsonl`。`LLM_BASE_URL` 默认 `https://api.openai.com/v1`，`LLM_MODEL` 默认 `gpt-4o-mini`；`LLM_API_KEY` 必须设置。

## 工作原理

```text
+------------------+   plain-text observation   +-----------------------+
|  LLM / human     | <------------------------- |  play.py / agent.py   |
|  (no vision)     | -------------------------> |  CLI / auto loop      |
+------------------+   one small JSON action    +-----------+-----------+
                                                             |
                                                             | validate() locally first
                                                             v
                                                 +-----------------------+
                                                 |  onein8b.py           |
                                                 |  Client / Session     |
                                                 |  validate / render    |
                                                 +-----------+-----------+
                                                             |
                                                             | POST /api/v1/live
                                                             | Authorization: Bearer <key>
                                                             v
                                                 +-----------------------+
                                                 |  1in8b Engine         |
                                                 |  https://1in8b.life   |
                                                 +-----------------------+
```

三条设计贯穿全部代码，也是 `tests/test_onein8b.py` 的测试对象：

1. **模型只见文本。** 每回合只有一段渲染后的观察：当前状态、本步新增事件、世界带来的事 `met`、决定卡、年度重心、支出表、结局。没有图片、HTML、base64 或浏览器界面。
2. **金钥与封存 token 永不进上下文。** 金钥只在本进程（环境变量、`--key-file`、仓库根 `.key`）；封存 token 只在会话文件和 `Client.live()` 的请求体里。`render()` 只读去除 token 后的字段，`agent.py` 的消息列表只放观察、模型原文与拒绝原因；日志与终端不打印两者。
3. **本地校验先于发送。** 模型给出的 JSON 先经 `parse_action()` 与 `validate()` 对照当前观察检查；不合法就抛 `ActionError`，不发 HTTP、不扣单位。`agent.py` 把拒绝文本反馈给模型重试。

`Client.live()` 对传输层失败（网络错误、响应中断与 HTTP 502/503/504）最多尝试 3 次（间隔 1.5 s、4 s）；429 与各类业务错误不自动重试。**开局只有在带 `seed` 时才重试**——不带种子重开一次会抽出另一段人生、重复扣费且丢掉第一个 token；单步与查看是确定性重放，最坏多计 1 单位。

## 模型看到什么、能回什么

每回合的观察都是自包含的：`state` 是全量快照，`events` 是本步增量，所有可选项都在文本里。下面截自 `life/turns.jsonl` 第 1 行（第 0 步开局，略有删节，`...` 为省略行）：

```text
=== 1in8b 人生模拟 · 文本观察 === | 第 0 步 | 进行中 | engine 0.12.3 | 本月已用 65/2000 单位 | 本次 2 单位
说明: simulated lives that follow real statistics: not real people, records, measurements or forecasts

【当前状态】
  姓名: 萬宇
  性别: 男
  年龄: 2
  年份: 2002
  出生年: 2000
  出生国: CHN
  国家/地区: CHN
  城市: 石家莊
  居住地(城/乡): 城镇
  工作代码: student
  工作: 學生
  ...
【自上次行动以来发生的事】
  [年龄 0] 你漏打了幾種疫苗。錯過接種日期後，就這樣過了一段時間。
  [年龄 0] 你腹瀉了好幾天，靠著口服補液鹽（ORS）才勉強康復。（腹瀉是5歲以下兒童的第三大死因（WHO））
  [年龄 1] 1歲。同一年在中國出生的男孩，約有98%至今仍活著。
  ...
【等待你的决定】
  决定卡: temper
  问题: 兩歲，陌生的外面世界
  选项（把 key 填进 choose）:
  - key="cur" | 盯著泥土和小石子看好一陣子
  - key="act" | 使盡全力跑出去
  ...
【支出表 sheet（可选，把 id 放进 buy 数组）】
  - id="dinner" | 和家人朋友聚餐·送禮 | does=人際關係 +4 · 幸福 +2；price_ppp=150；can=否；why=錢不夠
```

> `lang=zh` 在引擎中只提供**繁体中文（台湾用语）**，不存在 `zh-Hans`；字段名与代码值始终是英文。本 README 用简体中文说明，示例文本保留引擎原文。

模型每回合只回**一个 JSON 对象**（容忍 Markdown 代码围栏与前后缀文字，取第一个平衡的 JSON 对象）。全部字段都可选，但必须遵守当前观察：

| 字段 | 取值 | 作用与本地校验 |
| --- | --- | --- |
| `choose` | 当前 `decision.choices[].key` | 做出待决选择；有决定卡时必须给，无决定时不要给；不接受 `label`、序号或编造的 key |
| `focus` | 当前 `focus.options[].key` | 设定本年度重心；`options` 为空或未列出时省略 |
| `buy` | 当前 `sheet[].id` 的数组（也可传单个字符串） | 本步购买支出表条目；每个 id 必须存在且 `can` 不为 `false`，否则拒绝 |
| `until` | `"decision"`、`"year"` 或整数年龄 | 推进到下一个决定、下一个生日或指定年龄；省略即 `"decision"`；单次最多推进 25 年，超跨度拆步 |
| `view` | `true` | 只查看当前状态，0 单位；必须独占，不能与 `choose`/`focus`/`buy`/`until` 同时出现 |
| `say` | 字符串 | 一句内心话，只留在本地记录，不发给引擎、不扣单位 |
| `note` 等 | 字符串 | `note`/`comment`/`thought`/`message`/`reason` 同样仅本地记录，不发送 |

```json
{"choose":"cur"}
{"choose":"uni","focus":"learn","until":"decision"}
{"until":"year"}
{"view":true}
```

不认识的字段、观察里没有的 `key`/`id`、不可买的条目、`view` 与其它字段混用、以及人生结束后再行动，都会被本地拒绝；不消耗任何单位。

## 仓库结构

| 路径 | 一句话说明 |
| --- | --- |
| `onein8b.py` | 核心库（纯标准库）：`Client`、`parse_action`、`validate`、`render`、`render_rejection`、`Session`、`load_key` |
| `play.py` | 命令行桥：`new` / `action` / `view` / `show` / `status`，打印观察、管理会话与退出码 |
| `agent.py` | 全自动对局循环：调用 OpenAI 兼容 `/chat/completions`，写 `turns.jsonl`，支持 `--resume`、无效上限与断点续跑 |
| `getkey.py` | 自动领金钥：注册临时邮箱 → 发信给 `api@1in8b.life` → 收信 → 写 `.key`（不内置、不外发任何金钥） |
| `build.py` | 《万宇的一生》页面生成器：读 `life/turns.jsonl` → 写 `life/index.html` 与 `life/journal.md` |
| `assets/life.css` · `assets/life.js` | 页面样式与原生 JS（图表读数、索引跳转、滚动进度），构建时内联进单文件 HTML |
| `tests/test_onein8b.py` | 离线单元测试：解析、校验、渲染、会话 token 隔离、重试与金钥读取顺序（`python -m unittest discover -s tests`） |
| `life/` | 《万宇的一生》记录：`turns.jsonl`（逐回合原文，61 行）、`index.html`（可直接打开的单文件记录）、`journal.md`（纯文本全集） |
| `protocol/1in8b-text-protocol.zh-CN.md` | 文本对局协议规范：传输、开局条件、`/live` 状态机、字段、计量、错误与合规 |
| `protocol/openapi.json` · `protocol/reference/` · `protocol/catalogs/` | OpenAPI 契约快照、官方 API 文档文本、免金钥目录快照（国家 177、死因 28、职业 94 等） |
| `protocol/captures/` | 4 组真实 `/live` 应答快照（已去 token）及对应渲染观察：开局、决定、重心、结束 |
| `probe/` | 早期金钥获取的原始探测产物，含邮箱凭据；已忽略，请勿提交、分享或公开 |
| `runs/` | 本地运行产物（`session.json` 含封存 token、`turns.jsonl`）；`*.session.json` 已忽略，勿提交或分享 |
| `.github/workflows/pages.yml` | 推送时把 `life/index.html`（连同纯文本全集）发布到 GitHub Pages：<https://zoupidan.github.io/one-life/> |
| `.gitignore` · `.gitattributes` | 忽略 `.key`、`.one-life-mail*.json`、`*.session.json`、`probe/`、`runs/`、`.workbuddy/` 与缓存；统一 LF 行尾、PNG 二进制 |
| `LICENSE` | MIT 许可（代码）与 1in8b Engine 内容权利归属说明 |
| `README.md` | 本文件 |

`__pycache__/`、`.workbuddy/` 等是本地缓存或工具目录，不属于交付内容。

## 实验：《万宇的一生》

这是一段在真实引擎上跑完并落盘的 60 回合模拟人生：

| 项目 | 结果 |
| --- | --- |
| 开局条件 | `country=CHN`、`year=2000`、`place=town`、`fifth=3`、`seed=20000101`、`lang=zh`（未指定性别，由引擎抽取） |
| 开局 | 2000 年生于中国石家庄（城镇），家庭收入五等分第 3 档；引擎取名为萬宇，男 |
| 回合数 | 60 回合（60 个推进步） |
| 终局 | 90 岁、2090 年，在 CHN 因腹泻疾病（`diar`）去世；退休，研究生教育，已婚，有 1 个子女 |
| 终局数字 | 净财富 **4,651,375 PPP$**；健康 **32** / 幸福 **72** / 知识 **92** / 羁绊 **76** |
| 用量 | 开局响应月累计 65（本次 2）→ 终局 126；本段合计 **63 人生单位** |
| 引擎版本 | `0.12.3`（`meta.engine`），2026-12-18 运行 |

记录在 `life/`：

| 文件 | 内容 |
| --- | --- |
| `life/index.html` | 可直接在浏览器打开的单文件记录，离线阅读，不需要服务器 |
| `life/turns.jsonl` | 逐回合原文与结构化记录：`observation`、`action`、`answer`、`usage`、`note`、`say` 等（共 61 行，含第 0 步开局；不含 token 或金钥） |
| `life/journal.md` | 纯文本全集 |

网页叙事只作风格参照：NYT *Snow Fall* 的滚动叙事、The Pudding 的数据注释与编辑设计、Kinfolk 的留白节奏；不复制其素材、字体、插画或版式文件。

## 防呆与安全

### 本地校验与 `play.py` 退出码

`parse_action()` 从模型回复中取第一个平衡 JSON 对象；`validate()` 对照当前观察逐项检查。失败时不会请求引擎、不会消耗单位，`play.py` 把以下文本打到 stderr：

```text
【上一步行动被拒绝，未发送给游戏、未消耗单位】
原因: choose='...' 不在当前选项中。可选：...
```

| 退出码 | 含义 | 说明 |
| --- | --- | --- |
| `0` | 成功 | `new` / `action` / `view` / `show` / `status` 正常完成 |
| `2` | 引擎或网络错误 | 如 401、400、429、`token`、`live_state`；stderr 给出一句处置提示 |
| `3` | 行动被本地校验拒绝 | 未发送、未扣单位；按原因改成观察里存在的 `key`/`id` |
| `4` | 用法或会话冲突 | 如未结束会话存在却再次 `new`（未加 `--force`）、对已结束的人生 `action`/`view`、`--begin` 非法 JSON |

### 自动对局与中断恢复

- `--max-turns N`：本次运行最多走 N 个成功回合（默认 80）。达到上限时打印提示并以 `0` 退出，人生未必结束；加 `--resume` 继续。
- `--max-invalid N`：连续 N 次无效行动后停止（默认 3，退出码 `3`）。每次拒绝会反馈给模型并重试；成功一步后连续计数清零。
- `--resume`：读取 `<run-dir>/session.json` 接着走，并向 `turns.jsonl` 追加记录。不带 `--resume` 启动时，若会话尚未结束，直接以 `4` 拒绝。
- 可选控制：`--context-turns`（默认 6，至少 1；滚动保留最近几个回合的完整观察）、`--max-views`（默认 3；模型连续只回 `view` 时提示它做决定）、`--temperature`（默认 0.7）、`--model`、`--base-url`。
- 模型服务 429、500/502/503/504 或网络错误会在 `chat()` 内重试两次（2 s、6 s）；401/404 等直接报错退出。模型服务金钥与引擎金钥是两套凭据，互不替代。
- 此外：`2` 为引擎错误，`4` 为用法/配置错误（如缺 `LLM_API_KEY`），`130` 为 Ctrl-C 中断；中断后会话停在上一回合，可 `--resume`。

### 会话、金钥与 token

- **金钥**：只放环境变量 `ONEIN8B_API_KEY`、`--key-file` 指向的文件、仓库根 `.key`（或 `~/.config/onein8b/key`）。`load_key()` 不打印金钥；不要把金钥放进 URL、请求体、前端、日志、截图或 Git。
- **金钥泄露或遗失**：用同一邮箱再给 `api@1in8b.life` 发信，会得到新金钥、旧金钥立即失效，当月已用单位延续。**绝不外发、共享、出借或转售金钥。**
- **封存 token**：等价于这段人生的会话凭据，只存在于 `session.json` 与 `Client.live()` 的请求体；`Session._apply()` 在写入 `last` 前移除 token，`render()` 与 `--json` 都不会输出它。不要分享 `session.json`；分享实验请用 `turns.jsonl` 或 `life/` 下的记录。
- **会话写入**：先写临时文件再 `os.replace` 原子替换，并尽力设权限 `0600`；失败重试时保持同一请求体，不换行动、不丢旧 token。
- **会话冲突保护**：`play.py new` 遇到同一 `--session` 下未结束人生会以 `4` 拒绝，除非显式 `--force` 覆盖；`agent.py` 同理由 `--resume` 决定续跑或换 `--run-dir`。
- **免费查看**：`play.py view` 在线重看状态消耗 0 单位；`show` 与 `status` 完全离线，也不消耗单位。

### 429 与其它错误

| 错误 | 含义 | 处置 |
| --- | --- | --- |
| `429 rate` | 超过 30 次调用/分钟 | 等下一分钟窗口再继续；用 `--resume` 或重新执行 `action` |
| `429 month` | 月额度用尽，或本次调用将超额；整次拒绝、不计费 | 不要再开新人生；等 `resets` 给的重置时间，或按 `more` 升级，重置后 `--resume` |
| `429 free_day` | 免费池当日 300,000 单位共享额度耗尽 | 等下一个 UTC 日再继续 |
| `429 too_many` | 同 IP 或连接层频率过高 | 退避，降低并发与重试频率 |
| `400 token` | 封存 token 失效、过期（自开局起 90 天）或被改动 | 不能续跑；换 `--session` / `--run-dir` 用 `new` 或 `agent.py` 重开 |
| `400 live_state` | 行动与引擎当前状态不符（常见于旧会话或并发写同一 session） | 用 `view` 核对当前状态；确认没有两个进程共用同一会话文件 |
| `400 bad_request` / `not_in_world` / `too_much_work` | 参数非法、世界没有该出生条件、或所需工作量超过单次上限 | 放宽开局条件或减少请求规模；已做的工作可能计费 |
| `401 key` | 金钥缺失、写错、已轮换或已失效 | 同邮箱重新取钥并更新环境变量或 `--key-file` |
| 网络 / 502 / 503 / 504 | 传输失败或引擎暂时不可用 | 单步/查看已原样重试两次；仍失败时**不要换选项**，用同一行动原样重试（确定性重放，最坏多计 1 单位）；刚 `new` 的话先查额度再决定 |

`429` 均不会由 `Client.live()` 自动重试。注意区分：`month` 与 `free_day` 是额度问题，等待即可；`rate`/`too_many` 是频率问题，退避即可。

## 费用与限额

| 项目 | 免费计划 | 说明 |
| --- | --- | --- |
| 月额度 | 2,000 人生单位 / 月 / 金钥 | 用尽或本次将超额时整次调用拒绝、不计费（`429 month`） |
| 调用频率 | 30 次 / 分钟 / 金钥 | 超限 `429 rate` |
| 免费共享池 | 300,000 单位 / UTC 日 | 所有免费金钥共用；耗尽 `429 free_day` |
| 开局 | 1 单位；`year`（过去年份）/ `future` / `age` 为 2 单位 | `new` 时计费 |
| 推进 | 1 单位 / 步 | 包括 `until` 一次跨多年的步；单步最多 25 年 |
| 查看 | `view` 0 单位；`show` / `status` 0 单位 | `view` 在线，`show`/`status` 离线 |
| 一段完整人生 | 约 30–60 单位 | 2,000 单位约可跑 30–60 段（视长度与额外工作而定） |
| 封存 token 有效期 | 自开局起 90 天 | 过期只能重开；`ended` 后不再返回 token |

引擎在少数高工作量请求上可能按实际工作量多计（协议 §4.1）；精确余额以每次响应 `usage.used/quota` 为准。

## 合规与署名

- **署名**：展示或再发布任何人生、截图、统计、改写文本时，注明 `1in8b Engine (1in8b.life)` 并链接 <https://1in8b.life>。`life/` 记录文本与所有引擎生成内容归 1in8b Engine (1in8b.life) 所有并署名。
- **模拟声明**：全部人生都是模拟，依据真实统计生成；**不是**真实人物、真实记录、测量结果或预测。不得把模拟说成真实统计或官方预测。
- **禁止训练**：不得用引擎输出训练或微调 AI 模型，不得逆向引擎。
- **禁止转售/共享**：不得转售 API、共享/出借/出售金钥，也不得多邮箱、多地址刷取金钥绕过限额。
- **禁止真实决策**：不得把模拟结果作为对真实之人的决策依据（健康、保险、信贷、雇佣、住房、迁移等），不得用于赌博或欺骗性呈现。
- **内容边界**：不得复制 1 in 8 Billion 的名称、文本、美术或核心体验；不得批量抓取并发布可下载数据集。敏感内容默认关闭，确需研究时须遵守官方 *With care* 规范。
- **代码许可**：本项目代码以 MIT 许可发布，见 `LICENSE`；MIT 许可不改变引擎内容与 API 条款（<https://1in8b.life/en/api/#terms>）。

## 故障排查

| 症状 | 可能原因 | 处置 |
| --- | --- | --- |
| `未找到金钥` | 没设 `ONEIN8B_API_KEY`，也没找到 `--key-file` / `.key` | 运行 `python getkey.py` 自动领一把；或手动发信给 `api@1in8b.life` 再把金钥写进 `.key` |
| `金钥文件不存在` | 显式给了 `--key-file` 但路径不对（不会静默回退到别的金钥） | 改对路径，或去掉 `--key-file` 用默认查找顺序 |
| `[401 key]` | 金钥写错、失效或已被轮换 | 检查环境变量与 `--key-file`；用同一邮箱重新发信换取新钥 |
| `429 rate` | 一分钟内调用超过 30 次 | 等下一分钟，再用 `--resume` 或执行下一步 |
| `429 month` | 本月 2,000 单位用尽或本步将超额 | 不要新开人生；等 `resets` 时间或升级方案，重置后 `--resume` |
| `429 free_day` | 免费共享池当日耗尽 | 等下一个 UTC 日再继续 |
| `[400 token]` | 会话开始超过 90 天，或会话文件被改动 | 不能续跑；用新 `--session` / `--run-dir` 重新开局 |
| 行动被拒，`play.py` 退出码 3 | 用了观察里不存在的 `key`/`id`、买了 `can=false` 的条目、混用 `view` 等 | 看 stderr 的拒绝原因，只用当前观察列出的 key/id；`agent.py` 可 `--resume` 重试，必要时降低温度或修系统提示 |
| `还有一段没走完的人生` / `加 --resume`，退出码 4 | 会话文件里已有未结束人生 | 继续：`agent.py --resume` 或 `play.py action/view`；另开：换 `--session` / `--run-dir`，或 `play.py new --force` |
| `缺少 LLM_API_KEY`，退出码 4 | 没设聊天模型服务金钥 | `export LLM_API_KEY='...'`；这是模型服务的钥，不是 1in8b 金钥 |
| 模型服务 401/404/429 | `LLM_BASE_URL`、`LLM_MODEL` 或 `LLM_API_KEY` 不对，或模型服务限流 | 检查三个环境变量；429/500/502/503/504 已重试两次，再失败就等模型服务恢复 |
| 中文乱码 | Windows 终端代码页不是 UTF-8 | 用 Windows Terminal，或 `export PYTHONUTF8=1`；输出重定向到文件后用 UTF-8 打开 |

## FAQ

**Q：仓库里为什么没有现成金钥？我没有金钥怎么开始？**  
A：金钥与用量、责任绑定到个人邮箱，仓库不提供也不外发任何金钥。最省事是运行 `python getkey.py` 自动申领一把（它替你注册临时邮箱、发申请信、收信、写入 `.key`）；也可以自己用任意邮箱向 `api@1in8b.life` 发一封任意内容的邮件，几秒内回信得到你自己的免费金钥（一个邮箱一把，月额度 2,000 单位）。`getkey.py` 失败时请走手动路径，或稍后重试。

**Q：为什么 `--lang zh` 输出的是繁体中文？**  
A：引擎的 `zh` 只代表繁体中文（台湾用语），不存在 `zh-Hans`；另有 `en`、`ko`、`ja` 等共 20 种语言码。语言在开局时锁定，后续不能改；字段名与代码值始终是英文。

**Q：同一个 `seed` 一定得到同一段人生吗？**  
A：在相同引擎版本、相同 `seed`、相同 `lang`、相同行动序列下，答案确定且可重放。引擎升级后同 `seed` 可能不同；复现实验请记录 `meta.engine` 与调用日期（本仓库实验为 `0.12.3`，2026-12-18）。

**Q：`say` 会发给引擎或影响属性吗？**  
A：不会。`say`（以及 `note`/`comment`/`thought`/`message`/`reason`）只留在本地记录，不进入请求体、不扣单位；发给引擎的只有经校验的 `choose`/`focus`/`buy`/`until` 或 `view`。

**Q：可以拿本项目做商业产品吗？**  
A：代码是 MIT，可用于商业项目；但引擎内容与 API 受 1in8b 条款约束：必须署名 `1in8b Engine (1in8b.life)`、声明模拟性质、不得用输出训练模型、不得转售或共享金钥、不得用作真实个人决策依据。

## 致谢

感谢 **1in8b Engine (1in8b.life)** 提供引擎与文本对局协议；协议文档所列的数据来源（UN WPP/UN DESA、UN IGME、World Bank WDI、UNDP HDR、WHO GHE 等）构成了这些模拟人生的统计基础。

- 产品与引擎：<https://1in8b.life>
- API 文档：<https://1in8b.life/en/api/>
- 本仓库协议全文：`protocol/1in8b-text-protocol.zh-CN.md`
- 取钥：`api@1in8b.life`；一般问题：`contact@1in8b.life`

## 许可

本项目代码与自写文档采用 MIT 许可，见 [`LICENSE`](LICENSE)。该许可**不覆盖** `protocol/` 下的引擎协议、官方文档与目录快照，也不覆盖 `life/` 下的记录文本及任何由 1in8b Engine 生成的内容——这些内容归 **1in8b Engine (1in8b.life)** 所有并署名，适用其 API 条款（<https://1in8b.life/en/api/#terms>）。
