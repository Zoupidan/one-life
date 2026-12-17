# 1in8b Engine API v1 · 文本对局协议规范（Text-Play Protocol）

> 面向“只看得见纯文本的 LLM，通过外部编排器一步步过完一段人生”的工程规范：传输、开局条件、`/live` 状态机、响应字段、计量与错误、文本化封装（harness）与合规边界。所有示例均**不含金钥、不含真实封存 token**。

## 0. 文档信息

| 项目 | 内容 |
| --- | --- |
| 版本 / 日期 | 1.0 / 2026-12-18 |
| 引擎 / API / 地址 | 1in8b Engine `0.12.3`（`meta.engine`）；API `v1` `beta`；Base `https://1in8b.life`；交付 `protocol/1in8b-text-protocol.zh-CN.md` |

**证据来源与可信级别**（约定：`A > C > B(散文)`；标“待实测”者为文档/契约明确但本仓库未直接抓包验证的条目）

| 级别 | 来源 | 用途 |
| --- | --- | --- |
| A 实测定稿 | `protocol/captures/01-begin`、`02-step-decision`、`03-step-focus`、`04-ended`（`.response.json` + `.observation.txt`，2026-12-18 真实调用，已去 token；engine 0.12.3，tier free，lang zh） | 响应结构、取值与文本渲染的最终依据 |
| A 实测记录 | 全流程实跑（操作记述，未逐步留存转录）：KOR、seed 11、lang zh、待决时总选第一项并可负担时买第一项 → 50 计费步、102 岁结束，`death={"age":102,"cause":"ocd","where":"KOR"}`，`usage.used=57`（其中本段 51 单位，另 6 单位为同钥更早调用），约 104 秒（≈2 秒/步）；真实 begin + 5 步 harness 文本对局（`runs/smoke.*`，含 `choose`/`focus`/`buy` 买入自行车/`until:"year"`/`until:"decision"`/`view`）；一次瞬时断网重试成功 | 生命周期、计费、重试边界 |
| B 官方文档 | `protocol/reference/api-docs.zh-hans.txt`、`api-docs.en.txt`（`/en/api/` 全文：Endpoints、Lives on request、A life lived from outside、With care、Limits、Errors、Keys、Terms）；条款 `/en/api/#terms` | 规则、限额、合规、MCP、错误码全集 |
| C 契约 | `protocol/openapi.json`（OpenAPI 3.1.0，`/api/v1/openapi.json`） | 参数类型与枚举；与实测冲突处以实测为准（§7） |
| D 目录快照 | `protocol/catalogs/{index,countries,causes,jobs,groups}.json`（2026-12-18 抓取） | 代码表、枚举、语言列表 |

## 1. 结论速览（TL;DR）

**如何让 LLM 纯文本玩**：LLM 永远不接触金钥与封存 token。编排器（harness）调用 `POST /api/v1/live`，把响应渲染成一份“文本观察”喂给模型；模型只回一个小 JSON 行动；编排器本地校验后把行动与 token 一起回传引擎，循环直到 `ended:true`。

1. **出生**：`POST /api/v1/live`，body 为 `{}` 或开局条件（实测 `{"country":"KOR","lang":"zh","seed":7}` 可用，`lang` 在 begin body 中被接受）。得到 `state / events / met / decision / focus / sheet / usage` 与**新的封存 token**（1 单位；过去年份/未来世界/`age` 开局为 2 单位）。
2. **每回合**：`POST /api/v1/live`，body `{"token":"<封存令牌>", "choose":"…", "focus":"…", "buy":["…"], "until":"decision"}`（除 token 外均可选）；每步 1 单位；返回全新 token 与“自上次行动以来”的新事件、新状态、新决定/重心/支出表。
3. **结束**：某步返回 `ended:true` + `death{age,cause,where}`，**无 `token`/`decision`/`focus`/`sheet` 键**；停止循环并输出结语。

| 资产 | 只存在于 | LLM 可见 | 说明 |
| --- | --- | --- | --- |
| API 金钥（Bearer） | 编排器环境变量 / 服务器 / `harness/.key` | 否 | 引擎只存哈希；不入日志、观察文本、对话 |
| 封存 token | 编排器会话文件 `session.json` | 否 | 引擎不存人生状态，token 即全部状态 |
| 状态/事件/决定/文本 | 引擎响应 → 渲染后的文本观察 | 是（仅文本） | 每次响应的 `state` 是完整快照 |
| 模型行动 JSON | 对话 / 转录 | 是 | `choose/focus/buy/until/view`（`say` 仅本地） |

**计费直觉**：免费金钥 2,000 人生单位/月、30 次调用/分；一段完整人生约 30–55 个计费步（实测一局 50 步）；`view:true` 为 0 单位。

## 2. 站点与协议来源

| 通道 | 入口 | 认证 | 能力 | 适合文本对局 |
| --- | --- | --- | --- | --- |
| 网页版 1 in 8 Billion / Try（含课堂模式） | `https://1in8b.life` 及各语言版 | 浏览器按钮 / 金钥链接 | 出生、逐年选择，面向人 | 否（LLM 无法点击） |
| **Engine API v1 · `POST /api/v1/live`** | `https://1in8b.life/api/v1/live` | `Authorization: Bearer <key>` | 分步人生、`view`、`until`、`buy`、批量 ≤10 | **是（本规范主体）** |
| MCP 连接器 | `https://1in8b.life/mcp`（Streamable HTTP） | OAuth 2.1 + PKCE(S256)、`/oauth/register` 动态注册；访问令牌 1 小时、刷新令牌 90 天且每次轮换 | 工具 `live_a_life`、`compare_lives`、`meet_person`、`family_line` | 否：**MCP 不暴露 `/live`**（token 对聊天上下文过大） |
| 其它 HTTP 端点 | `/api/v1/life`、`/simulate`、`/person`、`/lineage`、目录端点 | Bearer（目录免钥） | 整段人生、统计展望、当代人物、家族线 | 辅助（§9） |

**为什么选 `/live`**：① 唯一“由外部逐步做决定”的端点，每步只回增量事件与待决事项；② 引擎无状态，单个 token 往返即可续局；③ MCP 工具面刻意不含它（token 过大）。完整文档 `https://1in8b.life/en/api/`（站内“简体中文”语言入口 `/zh-hans/` 另见官方说明快照 `protocol/reference/api-docs.zh-hans.txt`）；机读契约 `https://1in8b.life/api/v1/openapi.json`。

| 仓库参考文件 | 内容 |
| --- | --- |
| `protocol/reference/api-docs.{zh-hans,en}.txt` | 官方说明全文快照 |
| `protocol/openapi.json` | OpenAPI 3.1：10 条路径、`/live` 三种请求体 `oneOf`、`Error` schema、全部参数与枚举 |
| `protocol/catalogs/index.json`、`countries.json` | 端点清单、`lang` 20 语、条件枚举、`editions`、来源；177 国 `iso3`/`name`（13 语）/`region`（7 区） |
| `protocol/catalogs/causes.json`、`jobs.json`、`groups.json` | 28 死因码、94 职业码（含 `sector`）、58 少数群体（35 国）+ 8 个 `castes`（IND 4、NPL 4），均 13 语名称 |
| `protocol/captures/*` | 4 组真实响应（去 token）与对应文本观察（harness 第 0/1/2/50 步） |
| `harness/onein8b.py`、`play.py`、`llm_play.py`、`prompts/system_zh.md`、`system_en.md` | 参考实现与模型系统提示（见 §10） |

## 3. 传输与鉴权约定

### 3.1 请求约定

| 项 | 约定 |
| --- | --- |
| 方法/路径 | `POST https://1in8b.life/api/v1/live`；其余引擎端点 `GET`；`/live` 用错方法 → `405 method` |
| 请求头 | `Authorization: Bearer <key>`（引擎端点必带，目录端点免钥）；`Content-Type: application/json; charset=utf-8`；`Accept: application/json`；建议 `User-Agent: <应用名> (+用途; https://…)` |
| 请求体 | JSON 对象 UTF-8；三种形态：开局体、单步体 `{token,…}`、批量体 `{steps:[…]}`（§6.2） |
| 响应 | `application/json; charset=utf-8`；顶层键顺序实测 `meta, state, events, met, ended, decision, focus, sheet, usage`（HTTP 响应另含 `token`） |
| CORS | 已启用，网页可带用户自填金钥直连；**生产环境应在服务器端调用**——网页/下载版内置金钥可被读出并计入你的用量与责任 |
| 缓存 | 目录端点带 `ETag`（`If-None-Match` → `304`），建议缓存 1 小时；带 `seed` 的调用可缓存 1 天，不带 seed 每次新生；**命中缓存仍计单位** |
| 体积 | token 很大（capture 样本约 3.4 KB，`runs/smoke.session.json`（5 步、15 岁）实测约 16 KB，随年龄与家族数据增长）：只放请求体，不入 URL；请求体超限 → `413 too_large` |

### 3.2 `meta` 与 `usage`

```json
{"meta": {"api":"1in8b-engine","version":"v1","status":"beta","kind":"live","engine":"0.12.3","simulated":"simulated lives that follow real statistics: not real people, records, measurements or forecasts","docs":"https://1in8b.life/en/api/","terms":"https://1in8b.life/en/api/#terms","credit":"1in8b Engine (1in8b.life)","tier":"free"},
 "usage": {"month":"2026-12","unit":"life units","used":57,"quota":2000,"this_call":1}}
```

- `meta.kind` 在 `/live` 为 `"live"`；实测 `meta` 键为 `api, version, status, kind, engine, simulated, docs, terms, credit, tier`（OpenAPI 仅列 4 个并允许 `additionalProperties`）。`usage.used` 为该金钥本月累计（含本次），`this_call` 为本次计费，`quota` 为计划月额度，`month` 为 `YYYY-MM`。
- **版本策略**：v1 路径与字段不移除/改名，只增字段与参数；`meta.engine` 变化时同 seed 可能得到不同人生（已签发 live token 按其封存状态继续）；破坏性变更走 v2。复现必须记录 `meta.engine` 与日期，或改用研究冻结版 `engine=YYYY-MM`（每年 5 月/11 月冻结、保留一年；记录/决定文本限 `en`、`ko`）。

### 3.3 语言（`lang`）

- 20 个码：`en, ko, ja, zh, vi, fr, th, es, de, pt, ru, tr, id, it, ar, fa, uk, pl, hi, cs`（默认 `en`）。
- **`zh` 只提供繁体中文（台湾用语），不存在 `zh-Hans`/简体**；字段名与代码值（`M`/`F`、`town`/`village`、`economic_crisis`、死因码等）始终英文。目录 `name` 只有 13 种语言（含 `zh` 繁体，缺 `uk, pl, hi, cs, ar, fa` 等），缺省回退 `en`。
- `/live` 在 begin 时锁定语言（“A /live life keeps the language it began in”），后续步骤不可更改；实测 begin body 接受 `lang`。

### 3.4 金钥获取与保管

| 事项 | 规则 |
| --- | --- |
| 免费获取 | 从任意邮箱发**任何内容**的邮件到 `api@1in8b.life`，自动回信数秒内送达免费金钥（已验证：本团队由此取得并实际使用）；一个地址一把金钥 |
| 格式与传输 | `k8b` 前缀 + 下划线 `_` + 32 位十六进制（36 字符）；仅放 `Authorization: Bearer <key>` 请求头，不进 URL、前端、日志、截图、对话 |
| 遗失 / 停用 | 同一地址再发信 → 新金钥立即生效、旧金钥失效、当月已用单位延续；发主题含 `stop` 的邮件 → 金钥与记录删除 |
| 留存与监控 | 引擎只存金钥哈希、计划、创建时间、当月用量与调用种类计数（不存明文）；记录每月调用种类与选项（尤其 `sensitive`、`suicide`、身份条件、检索），不记录答案用途；违反条款可无预警停用 |
| 轮换影响 | 换钥或停用会断开所有 MCP 连接，需以新钥重连 |

## 4. 计量与限制

### 4.1 人生单位（life units）计费规则

| 操作 | 名义计费 | 备注 |
| --- | --- | --- |
| `POST /live` 开局 | 1 单位；`year`（过去年）、`future:1`、`age`（今天活着的人）为 2 单位 | 实测 `{"country":"KOR","lang":"zh","seed":7}` 的 begin `this_call=1` |
| `/live` 单步（推进） | 1 单位/步 | 含 `until` 跨多年推进（实测仍只计 1 单位） |
| `/live` 查看 / 批量 | `view:true` **0 单位**（返回同一状态的 token，实测 `this_call:0`）；批量每推进步 1、每 view 0，≤10 步，整次只计 1 次“每分钟调用” | — |
| `GET /life`、`/simulate` | 每命 1 单位（过去年/未来 2）；`/life` 免费 ≤5 条/次；`/simulate` 男女分别计、多 run 各自计，免费 ≤60 单位/次 | `n` 条用 `seed, seed+1, …` |
| `GET /person`、`/lineage` | `/person` 每遇到 1 人 2 单位（今日新生儿 1），检索时每个 `tries` 都计（默认 10、≤200）；`/lineage` 每代 2 单位，重试的生命按其工作量计（`generations` 2–5、`tries` 1–5） | — |
| 稀有条件的额外工作 | 正常不额外计；抽取量超过名义 1.5 倍时，按约“每抽 400 个出生或每活 100 年 = 1 单位”计入 `usage.this_call` | 稀有组合或高龄人物可能显著超名义；超出计划前以 `too_much_work` 停止并计已做工作 |
| 月度超额 | 整次调用拒绝、不计费（`429 month`；`resets` 下月起始日、`more` 方案链接） | 命中缓存也计费 |

### 4.2 计划与限额

| 计划 | 价格 | 每月单位 | `/life` 每次最多 | `/simulate` 每次最多 | 每分钟调用 |
| --- | --- | --- | --- | --- | --- |
| Free | US$0 | 2,000 | 5 条 | 60 单位 | 30 |
| Builder | US$9/月 或 US$90/年 | 200,000 | 50 条 | 400 单位 | 300 |
| Studio | US$69/月 或 US$690/年 | 5,000,000 | 100 条 | 400 单位 | 1,500 |

- 其它限额：单步 `until` 最多推进 **25 年**；批量 `steps` ≤**10**；`/simulate` ≤4 国 × 6 世界且 ≤8 run；token 自人生开始起 **90 天**有效；免费金钥全站共享 300,000 单位/UTC 日（`429 free_day`，次日恢复）；目录约 60 次/分、单 IP 超 120 次/分 → 429。公共用途（高校/研究所、教学、非营利、公共机构、新闻，且不营利）可申请免费一年 Builder 规模：用接收（或将要接收）金钥的地址写信到 `contact@1in8b.life`，说明身份与用途。

## 5. 开局条件参数表（`POST /live` begin body）

Body 为 `{}`（完全按世界真实出生比例抽取）或下列可选字段任意组合；未知字段或非法值 → `400 bad_request`；世界没有或过于稀有的组合 → `400 not_in_world`（引擎通过多抽出生寻找，可能计额外工作或 `too_much_work`）。

| 参数 | 取值 | 语义 | 单位 |
| --- | --- | --- | --- |
| `country` | ISO3（177 个，见 `/api/v1/countries`） | 出生国；省略按出生比例抽 | 见 §4 |
| `sex` | `female` \| `male` | 出生登记性别；省略抽取 | — |
| `year` | 整数 1950–2025（OpenAPI、站点与工具一致；文档散文另写 1930–2025，§7 #1） | 出生在过去年份，逐年按当年真实世界推进（含危机、战争与 2026 后的预测） | 2 |
| `future` | `1`（或 `0`） | 生于今天、走进未来世界（UN WPP 2024 中方案 + 历史频率冲击 + AI 改变工作 + 老龄化 + 变暖）；不可与 `year` 同用 | 2 |
| `age` | 整数（工具限 0–76；OpenAPI 未标范围） | 不从出生开始，作为“今天活着的某岁之人”开始 | 2 |
| `fifth` | `1`–`5` | 出生家庭在该国收入五等分的位置（1 最穷） | — |
| `place` | `town` \| `village` | 出生在城镇或乡村 | — |
| `faith` | `christian, muslim, hindu, buddhist, jewish, none, folk, sikh, other` | 家庭信仰 | — |
| `group` | `/api/v1/groups` 的 `id` 或 `majority` | 出生群体；他国为多数群体 | — |
| `disability` | `movement, hearing, sight, autism, intellectual, none` | 先天残疾（前三者为先天身体残疾） | — |
| `orientation` | `straight, gay_lesbian, bisexual, asexual` | 性取向，12 岁抽取；法律惩罚之地隐藏（`kept_hidden`） | — |
| `caste` | IND：`dalit_not_scheduled, general, obc, scheduled_caste`；NPL：`dalit, janajati, khas_arya, madhesi` | 国家统计自用类别，非等级排行；随 `country` | — |
| `gender` | `trans_woman, trans_man, non_binary, cisgender` | **仅 `sensitive:1` 且 `country` 为 CAN/GBR/USA**（有全国计数处）；12 岁抽取；`sex` 仍为出生登记性别 | — |
| `policy` | `auto`（默认）\| `ambitious` | 未指定 `choose` 时默认策略：多数人怎么选 / 更有企图心 | — |
| `pick` | `"card:choice,card:choice"`（`/live` 也接受对象） | 对特定决定卡预设选择，如 `"college:uni,emigrate:go"` | — |
| `sensitive` | `1` / `0` | 请求默认留在读者设备的敏感行（药物依赖、性暴力（15 岁以下永不出现）、家暴、辅助死亡、跨性别经历等），每行附求助资源 | — |
| `suicide` | `1` / `0` | 允许自杀作为死因并出现在记录中，附求助热线；未开启时相关死因留空 | — |
| `seed` | 整数 0–4294967295 | 同引擎版本 + 同 seed + 同 lang 得到同一人生；省略则每次新生（响应回报所用 seed） | — |
| `lang` | 20 语言码（§3.3） | 锁定本段人生的事件/决定/名称语言；**实测 begin body 接受**（不写则 `en`） | — |

**敏感内容开关伦理**：默认关闭；只在研究/教学确有需要时设 `sensitive:1`/`suicide:1`，并按官方“With care”展示（无方法、无细节、附求助资源、不面向儿童、不作奖励/评分/玩笑）。跨性别人生以其选择的姓名与所生活的性别相称；种姓只按数据呈现待遇差异，绝不呈现为高低等级。

**开局实测样例**（`captures/01-begin.response.json`，请求 `{"country":"KOR","lang":"zh","seed":7}`，token 已去，节选）：

```json
{"meta":{"engine":"0.12.3","kind":"live","tier":"free","…":"…"},"state":{"age":2,"year":2028,"country":"KOR","place":"town","job":"student","name":"張俊宇","sex":"M","born_in":"KOR","born_year":2026,"city":"蔚山","education":"none","children":0,"partner":null,"kids":[],"mother":{"alive":true,"age":31,"job":"homemaker","at_home":true},"siblings":[],"…":"…"},"events":[[0,"你接種了基本疫苗（DTP·麻疹）。","2023年，全球84%的嬰兒完成了三劑DTP疫苗接種（WHO·UNICEF）"],[1,"1歲。同一年在韓國出生的男孩，幾乎所有人至今都還活著。"],["…"]],"met":[],"ended":false}
{"decision":{"id":"temper","question":"兩歲，第一次見到的客人","about":"…","fact":"…","choices":[{"key":"cur","label":"把客人的包包和鞋子仔細看了好一陣子","note":null},"…"]},"focus":{"now":null,"options":[]}}
{"sheet":[{"id":"dinner","name":"和家人朋友聚餐·送禮","does":"人際關係 +4 · 幸福 +2","price_ppp":1217,"can":false,"why":"錢不夠"}],"usage":{"month":"2026-12","unit":"life units","used":2,"quota":2000,"this_call":1}}
```

## 6. `/live` 分步对局协议

### 6.1 状态机

```text
BEGIN({}) ─► ANSWER(ended=false, token=T0, decision=D0?, focus, sheet)
               │ STEP(T_i, choose?, focus?, buy?, until?)   推进 1 单位；view 0 单位
               ▼
           ANSWER(ended=false, token=T_{i+1}, …) ─► … ─► ANSWER(ended=true, death, 无 token/decision/focus/sheet 键)
               │                                              │
               └─ 复用较早的 T_k + 不同 choose ⇒ 从该节点分叉      └─ 用送入终局的旧 token 仍可打开终局前状态
```

人生在**任一步**都可能结束（`until:"decision"` 在晚年可能一次跨数年直接走到死亡）；每个推进步返回全新 token，旧 token 仍有效。

### 6.2 三种请求体

| 形态 | Body | 说明 |
| --- | --- | --- |
| 开局 | `{}` 或条件对象（§5）；可含 `lang`、`seed` | 推进到第一个决定（或更早结束）；无 `token` 字段 |
| 单步 | `{"token":"<T>","choose":"key","focus":"key","buy":["id"],"until":"year"}` | `token` 必填，其余均可省略（省略 `choose` 由 `policy`/`pick` 决定，`until` 默认 `"decision"`） |
| 查看 | `{"token":"<T>","view":true}` | 0 单位、不推进、返回同一状态与 token（实测 `this_call:0`），可继续沿用；`view` 独占，不与 `choose/focus/buy/until` 混用 |
| 批量 | `{"steps":[{…},{…},…]}`（≤10） | 按序返回；每项为单步答案或该项错误 `{error,code}`；响应含 `results` 数组（OpenAPI 描述，**外层形态待实测**）；整次只计 1 次/分钟 |

**单步字段语义**

| 字段 | 取值 | 规则 |
| --- | --- | --- |
| `token` | 字符串（必填） | 上一步响应里的 token；过期/篡改 → `400 token` |
| `choose` | 当前 `decision.choices[].key` | 有决定时可省略 → 用 `policy`/`pick` 决定；无决定而给出不符的 `choose` → `400 live_state`；已结束人生再推进 → `400 live_state`（或 `token`） |
| `focus` | 当前 `focus.options[].key` | 年度重心（影响当年属性走向）；`options` 为空时必须省略 |
| `buy` | 支出表 `id` 的数组（OpenAPI 也允许单字符串） | 在**本步 `choose` 生效之后、人生继续之前**扣款生效；只能买当前 `sheet` 中 `can:true` 的项；不可买项带 `why`（如 `"錢不夠"`，或 `null` 表示不在可购条件） |
| `until` | `"decision"`（默认）\| `"year"` \| 整数年龄 | `"decision"`：推进到下一个需要决定的时刻；`"year"`：推进到下一个生日，途中遇决定即停；整数年龄：推进到该年龄，途中决定由默认政策与 `pick` 处理，**单次最多推进 25 年**（跨度超限应拆多次） |
| `view` | `true` | 仅查看，与其它行动字段互斥；`view:false` 无意义 |

### 6.3 响应字段（实测 0.12.3）

**未结束**（顶层键顺序）：`meta, state, events, met, ended, decision, focus, sheet, usage` + HTTP 响应中的 `token`。
**已结束**（顶层键顺序）：`meta, state, events, met, ended, death, usage` —— **`token`、`decision`、`focus`、`sheet` 四个键完全缺席（不是 `null`）**。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `meta` / `usage` | object | 见 §3.2；每次响应原生携带 `engine`、`tier`、`credit` |
| `state` | object | 当前完整快照（§6.4）；每步全量给出，客户端无需自行累加 |
| `events` | array | **自上次行动以来**新增文字事件：`[age, text]` 或 `[age, text, source]`；第三项 `source` 是带真实数字时的引用字符串；开局响应覆盖出生到第一个决定的全部事件；终局响应含最后几年的经过直到死亡句 |
| `met` | array | 世界带来的事 `{age, year, kind}`，可附加 `severe`、`near`、`what`（§6.5）。实测与当段 `events` 对应（ended 样本只含最后推进区间的 1 条）；按“本段新增”理解，全生涯统计需客户端累计去重 |
| `ended` / `death` | bool / object | `ended:true` 即人生结束、该 token 不再推进；`death` 仅结束时出现：`{"age":102,"cause":"ocd","where":"KOR"}`；`cause` 为 `/api/v1/causes` 代码（`ocd`=其他疾病），未开 `suicide:1` 时自杀死因留空（`null`） |
| `decision` | object \| null | 等待你的决定；无决定时为 `null`（键存在）；结束时键缺席 |
| `focus` | object | `{"now": <key\|null>, "options":[{"key","name","does"}…]}`；选项可为空数组（实测 2 岁、5 岁样本 `options:[]`、`now:null`）；通常 7 岁起出现 5 个选项 |
| `sheet` | array | **顶层 JSON 数组**（不是对象）：`[{id, name, does, price_ppp, can, why}…]`；实测始终至少含 `dinner`，随年龄/财力出现 `own_bike`、`gear@lv`、`gear@new` 等 |
| `token` | string | 仅 HTTP 响应且仅未结束时出现；封存的新状态，写入会话文件，绝不进日志/观察（captures 已剔除） |

**`decision` 对象（`captures/03-step-focus.response.json`）**

```json
{"id":"hobby","question":"找到喜歡的事","about":"你想到了幾件空閒時想試試看的事。","fact":null,"choices":[{"key":"screen","label":"看韓劇","note":"幸福+ 健康−"},{"key":"sp_baseball","label":"棒球","note":"幸福+ 健康+ 人際關係+"},{"key":"sp_football","label":"足球","note":"幸福+ 健康+ 人際關係+"},{"key":"none","label":"還沒有特別喜歡的事","note":null}]}
```

`id` 为决定卡代码（实测 `temper`、`reflect`、`hobby`、`sm_pocket`、`petq`）；`question` 短标题；`about` 情境说明；`fact` 研究事实或 `null`；`choices[].key` 用于 `choose`，`label` 为显示文本，`note` 为提示（可为 `null`）。

**`focus` 对象（实测）**

```json
{"now":"help","options":[{"key":"study","name":"讀書","does":"知識↑ 幸福↓"},{"key":"play","name":"朋友·玩耍","does":"人際關係↑ 幸福↑"},{"key":"help","name":"幫忙家裡","does":"家人↑ 知識稍↓"},{"key":"sport","name":"運動","does":"健康↑ 運動類興趣技能↑"},{"key":"hobby","name":"興趣","does":"幸福↑ 興趣技能↑"}]}
```

选项字段是 `name` / `does`（**不是 `label`**）；`now` 为当前生效重心（可为 `null`）；`options` 为空时本轮无法设置重心，发送 `focus` 会被拒绝。

**`sheet` 支出表（实测）**

```json
[{"id":"own_bike","name":"自行車","does":"幸福 +3 · 騎車的話健康 ↑","price_ppp":186,"can":true,"why":null},{"id":"dinner","name":"和家人朋友聚餐·送禮","does":"人際關係 +4 · 幸福 +2","price_ppp":1217,"can":false,"why":"錢不夠"},{"id":"gear@lv","name":"裝備·課程（實力 ↑）","does":"提升實力，或尋找新的興趣 · 興趣最多三個","price_ppp":2028,"can":false,"why":null}]
```

`price_ppp` 为 PPP 美元价格；`can` 表示当前是否可买；`why` 为不可买原因（`"錢不夠"` 或 `null`）。`buy` 可一次给多个 id；购买发生在 `choose` 之后、推进之前——本步 `choose` 引起的收入变化不能用于支付同一响应 `sheet` 中当时 `can:false` 的条目（以响应给出的 `can` 为准）。

### 6.4 `state` 字段（实测键顺序）

| 字段 | 类型 | 含义 / 实测取值 |
| --- | --- | --- |
| `age` / `year` | int | 当前年龄与公历年份（2026 年出生，2 岁时 `year:2028`；终局 `age:102, year:2128`） |
| `country` / `place` | string | 当前居住国 ISO3（`KOR`）；`place`：`town`/`village` |
| `job` / `job_name` / `working` / `in_school` | string / bool | 职业代码（`student`、`retired`、`homemaker`、`finance` 等，见 `/api/v1/jobs`）与本地化名称（`學生`、`退休`）；是否在工作 / 在上学 |
| `income_ppp` / `net_worth_ppp` / `income_percentile` | int / float | 年收入、净财富（PPP 美元，幼年为 0）；收入全国百分位 0–1（终局 0.022；幼年可为 `null`） |
| `health` / `happiness` / `knowledge` / `bonds` | int | 0–100 量尺：健康、幸福、知识、羁绊（社会关系） |
| `education` | enum | `none, primary, lower_secondary, upper_secondary, university, graduate`（终局样本 `university`） |
| `partnered` / `married` / `partner` / `children` / `kids` | bool / object\|null / int / array | 有伴侣 / 已婚 / 伴侣对象（文档：含工作与信仰）/ 子女数 / 子女列表（文档：在家、出国、已婚、工作；实测样本多为空数组） |
| `electricity_at_home` / `home_owned` / `abroad` / `refugee` | bool | 家里有电 / 自有住房 / 居住在国外 / 难民身份 |
| `name` / `sex` / `born_in` / `born_year` / `city` | string / int | 姓名（本地化）；`M`/`F`；出生国；出生年；城市名（城镇 `"蔚山"`；乡村样本为 `null`） |
| `mother` / `father` / `siblings` | object / array | `{alive, age, job, at_home}`（去世后 `alive:false, age:null, job:null, at_home:false`）；`siblings[{age, sex, older, at_home}]`，可为空 |
| `household` / `who` | object | `household{size, with:{mother, father, stepfather, partner, other_wife, siblings:int, children:int, stepchildren:int}}`；`who{faith, group, orientation, disability:[], caste}`（`orientation` 12 岁前 `null`，终局 `asexual`；`group`/`caste` 无则 `null`；`sensitive:1` 时可含 `gender`） |

**前瞻兼容**：官方允许响应与 `state` 出现额外字段；客户端须忽略未知字段并从 `state` 渲染，不得以键数或顺序做硬断言。

### 6.5 `met` 世界事件

实测终局样例：`"met":[{"age":96,"year":2122,"kind":"economic_crisis"}]`。`kind` 取值（文档）：历史冲击 `war, war_in_birth_country, war_ended, famine, mass_violence, economic_crisis, pandemic, independence, earthquake, tsunami, flood, storm, drought, heatwave`（可带 `severe:bool`、`near:bool`；`near:true` 亲历、`false` 作为新闻传来）；地方/经济 `power_cuts, factory_jobs, price_rise, price_fall`（带 `what`：赖以为生的作物或金属）；家庭现代化里程碑 `electricity, home_tv, home_phone, home_computer, mobile_phone`。仅“本人遇到过”的事件计入；被“With care”省略的行也不计数。

### 6.6 token 生命周期、确定性与分支

| 属性 | 规则 |
| --- | --- |
| 形态与有效期 | 不透明字符串（URL 安全字符集、无空白；体积随人生增长，实测约 3.4 KB–16 KB 以上（5 步、15 岁约 16 KB））；不可读、不可改、不可伪造；自该人生**开始**起 90 天有效，过期返回 `token` 错误，只能重新开局 |
| 服务端存储与更新 | 引擎不保存人生状态，token 即封存状态（含完整性保护，篡改 → `token` 错误）；每次推进（及 view）返回新 token，客户端用新 token 覆盖会话文件中的旧 token，失败时不要丢弃旧 token |
| 确定性与分支 | 同一 token + 同一选择（含 `focus/buy/until`）永远得到同一答案；因此**网络歧义重试是安全的**，不会分叉人生（最坏多计 1 单位，§8.3）。保留较早 token 并换一个 `choose`，即从该节点走出另一条路 |
| 终局 | 结束响应无 `token` 键（文档写 `null`，以实测为准）；用**送入终局那一步的旧 token** 仍可打开终局前状态；结束状态不可再推进 |
| 语言与安全 | 语言在 begin 时封存；token 等同“人生会话凭据”：不打印、不进 LLM 上下文、不提交版本库 |

### 6.7 预算估算

| 场景 | 估算公式 | 示例 |
| --- | --- | --- |
| 单段 `/live` 人生 | 1（或 2）+ 推进步数 × 1 | 实测 50 步、102 岁 = 51 单位（当月计数 57 含更早 6 单位，§7 #10） |
| 文本对局运行（1 人） | 同上；view 0 单位 | 免费 2,000/月 ≈ 数十段完整人生 |
| 分支实验 | 保留深度 k 的 token 快照，每条分支逐步计费 | 3 分支对照 ≈ 3 × 单段 |
| `/simulate` 两国对比 | 每国 30 单位（今天）或 60（指定年份）；`n=15` 男女各 15 → 30 单位 | 免费 2,000/月 ≈ 33 次（指定年份 ≈ 16 次） |

## 7. 实测校正与文档差异表

| # | 项目 | 文档 / OpenAPI 说法 | 实测（engine 0.12.3） | 工程建议 |
| --- | --- | --- | --- | --- |
| 1 | 出生年份范围 | 文档散文 1930–2025；OpenAPI、站点示例与 harness：1950–2025 | 工具与示例均按 1950–2025；未逐一边界抓包 | 以 1950–2025 为准；越界按 400 处理并透传 `error` 文本 |
| 2 | 结束响应的 token | 文档“token is null”；OpenAPI `token: [string,null]` | **整个 `token` 键不存在**；`decision`/`focus`/`sheet` 键也缺席 | 用 `resp.get("token")`；以 `ended is True` 判终局；不硬断言键存在 |
| 3 | `sheet` 形态 | OpenAPI 无 schema，文档只说“what can be spent on now” | 顶层是 **JSON 数组**，元素 `{id,name,does,price_ppp,can,why}`；`why` 可为字符串或 `null` | 按数组解析；harness 兼容对象包装以防未来变化 |
| 4 | `focus` 选项字段 | 文档/OpenAPI 未定义字段名 | `{key,name,does}`，**没有 `label`**；`now` 可为 `null`；`options` 可为空数组 | 渲染 `name`/`does`；空数组时隐藏并禁止发 `focus` |
| 5 | `zh` 语言 | 文档：`zh (Traditional, Taiwan usage)`；语言表无 `zh-Hans` | `lang=zh` 返回繁体中文；字段名与代码值保持英文 | 提示词、界面统一注明“繁体中文”，不承诺简体 |
| 6 | `meta` 字段 | OpenAPI 仅列 `engine, simulated, tier, credit` | 完整为 `api, version, status, kind, engine, simulated, docs, terms, credit, tier` | 记录 `engine`（复现）与 `tier`（额度）；忽略未知新增键 |
| 7 | `lang` 能否放 begin body | 参数总表把 `lang` 列为引擎通用参数，`/live` 章节未点名 | `{"country":"KOR","lang":"zh","seed":7}` 生效并锁定语言 | 开局即传 `lang` |
| 8 | `/live` 顶层字段 | 文档 `A life lived from outside` 段列 `state, events, decision, focus, sheet, ended, token`，未提 `met` | 始终含 `met`（位于 `events` 与 `ended` 之间），并含 `meta`、`usage` | 以实测 9+1 键为准 |
| 9 | `met` 累计范围 | 文档 `/life` 说“in order”全生涯；`/live` 未明说 | ended 样本 `met` 只含最后推进区间（96 岁）的 1 条，与当段 `events` 对应 | 视为“本段新增”；全生涯统计按 `(age,year,kind)` 去重累计 |
| 10 | 每步 1 单位 | 文档：begin 之后每步 1 单位 | 50 计费步 + begin = 51 单位；结束 `usage.used=57` 是当月累计，之前同钥已用 6 单位（1 次验证 + 1 次开局 + 4 步手动探测），差值 51 与步数完全相等；`until:"year"` 与跨多年 `until:"decision"` 也均只 +1 | 每步按 1 单位预算；用相邻响应 `usage.used` 差值核对（`this_call` 通常为 1） |
| 11 | token 体积 | 文档仅说“too large for a chat” | capture 样本约 3.4 KB；`runs/smoke.session.json`（5 步、15 岁）约 16 KB，随年龄增长 | 仅 POST body；设 1–2 MB 读上限；不截断、不比较、不打印 |
| 12 | 批量响应外层 | OpenAPI 200 描述提到 `results` 数组（每项答案或 `{error,code}`） | 未实测批量 | 首次使用前做一次 2 步小批量验证；单步对局可不用批量 |
| 13 | `/person` 年龄 | OpenAPI `age` 0–76；文档散文“0 to 96” | 未逐一验证 | 用 0–76，越界按 400 处理 |
| 14 | 参数与状态取值 | 参数 `female/male`、`town/village`；OpenAPI `/live` begin schema 把 `fifth` 等标成 `string` | `state.sex` 为 `M`/`F`；`state.place` 为 `town`/`village`；`state.city` 乡村出生为 `null` | 参数与状态分别映射；按自然 JSON 类型发送数字参数（`fifth` 传整数） |

## 8. 错误模型

### 8.1 响应形态

所有错误均为 JSON：`{"error":"<人读说明>","code":"<程序用代码>","status":<HTTP 状态>}`，可附 `docs`、`keys`、`more`（升级/方案链接）、`resets`（月度或日度重置时间）。实测 401 示例（链接值省略）：

```json
{"error":"the engine needs a key…","code":"key","status":401,"docs":"…","keys":"…"}
```

### 8.2 HTTP 状态与 `code`

| HTTP | `code` | 含义 | 是否重试 |
| --- | --- | --- | --- |
| 400 | `bad_request` | 参数非法（枚举/类型/范围/未知字段/`until` 跨度过大） | 否——修正请求 |
| 400 | `not_in_world` | 世界没有或过于稀有的出生条件，或没人活到该年龄 | 否——放宽条件或减少 tries |
| 400 | `too_much_work` | 本次所需工作量超过计划单次上限（已计已做工作） | 否——减少人数/条件/tries |
| 400 | `plan_size` | 超过计划单次上限（如 `/life` >5 条、`/simulate` >60 单位） | 否——降 n |
| 400 | `token` | `/live` token 无效、过期（>90 天）或被篡改 | 否——重新开局 |
| 400 | `live_state` | 行动与当前状态不符（无决定却 `choose`、已结束再推进、买不可买项等） | 否——按当前观察修正 |
| 401 | `key` | 无金钥或金钥不认识/已失效 | 否——检查配置或重新取钥 |
| 404 / 405 / 413 | `not_found` / `method` / `too_large` | 路径不存在 / 方法不支持（`/live` 仅 POST）/ 请求体过大 | 否 |
| 429 | `rate` | 超过每分钟调用数 | 是——退避到下一分钟窗口 |
| 429 | `month` | 本月单位用尽或本次将超额（整次拒绝、不计费；看 `resets`/`more`） | 否——下月或升级 |
| 429 | `free_day` | 免费金钥全站每日 300,000 单位上限（看 `resets`） | 是——等下一 UTC 日 |
| 429 | `too_many` | 同 IP 等频率过高（目录/连接层） | 是——退避 |
| 503 等 / 5xx / 网关 | `unavailable` 或（非 JSON 或无 `code`） | 引擎暂时不可用（beta 期可能短暂故障）/ 502/503/504 等 | 是——指数退避，原样重发同 body，可用 `view` 探活（§8.3） |
| 网络层 | `network` / `bad_json`（harness 归类） | 超时、连接在响应前被关闭、非 JSON 响应 | 谨慎重试（§8.3） |

### 8.3 重试边界与确定性重放

- **绝不重试**：`bad_request`、`not_in_world`、`too_much_work`、`plan_size`、`live_state`、`token`、`key`、`not_found`、`method`、`too_large`、`month`、`free_day`（除等到 `resets`）、鉴权失败——必须改请求或改配置。
- **可重试**：`rate`（等到下一分钟）、`unavailable`、HTTP 502/503/504、连接在收到响应前被关闭/超时等**歧义失败**。harness `Client.live` 对状态 `0/502/503/504` 最多尝试 3 次（间隔 1.5 s、4 s），其它错误不自动重试。
- **为何重试不会分叉**：对 `/live`，同一 `token` + 同一 `choose/focus/buy/until` 永远产生同一答案；若首次请求其实已被处理，重发同一 body 仍得到同一结果（最坏占用 1 个额外单位）。因此重试必须**原样重发同一 body**，不要换 `choose`，不要先丢旧 token。
- **歧义后的核对**：重试仍不明时，用旧 token 发 `{"token":"<T>","view":true}`（0 单位）确认状态；若 `view` 返回的状态已推进，改用 `view` 响应中的 token。
- **批量注意**：批量中每项独立成败；某项 `live_state` 不会回滚其它项，重试整批可能重复计费已成功项——批量仅用于幂等只读 `view` 或可接受重放的场景。
- **面向模型的“软错误”**：`bad_request`、`live_state`、`too_much_work`、`plan_size`、`not_in_world` 在 `llm_play.py` 中归为 `SOFT_CODES`，作为“被拒绝的一步”反馈给模型（未推进、未扣单位）；其余错误终止运行并提示操作者。

## 9. 其它端点速查

引擎端点均需 `Authorization: Bearer`；目录端点免钥、带 ETag。响应均含 `meta` 与引擎端点的 `usage`。

| 端点 | 关键参数（均可选） | 主要响应字段 |
| --- | --- | --- |
| `GET /api/v1/life` | `country, sex, year(1950–2025), future=1, fifth, place, faith, group, disability, orientation, caste, gender(需 sensitive=1), policy, pick, sensitive=1, suicide=1, seed, lang, n(免费≤5), to, record=1\|brief, trace=1, decisions=1, engine=YYYY-MM` | `query`、`lives[]`：`seed, country, born_year, sex, name, born_in_city, education, education_at_25, jobs[{id,from,to}], first_partner_age, children, first_child_age, siblings, moves[{age,to,refugee}], age_at_death, cause_of_death, died_in, who, family_at_birth, met[], now(当 to), trace, decisions, record` |
| `GET /api/v1/simulate` | `country`（≤4 个逗号分隔）、`years`（≤6 个：年份/`today`/`future`，≤8 run）、`sex, fifth, place, faith, group, disability, orientation, caste, gender, policy, pick, sensitive, suicide, seed, year, future, lang, n(默认 30), by, at(≤6 个年龄), engine` | `female`/`male`（或所问性别）：`age_at_death{mean,percentiles}`, `survival{"1","5","18","40","65","80","90"}`, 死因分布, `born_in_city`, `at_40{education,working,sector,income…}`, `at_ages`, `met`, 家庭/迁移指标；多国/多世界另有 `runs[]`；`by` 时 `groups` |
| `GET /api/v1/person` | `country, sex, age(0–76), fifth, place, faith, group, disability, orientation, caste, gender, policy, pick, sensitive, suicide, seed, record, trace, decisions, lang, n, token=1`；检索：`job, education, partnered, children, abroad, working, tries(默认 10，≤200)` | `state`（同 §6.4 风格，含 `family_at_birth`）、`token`（仅 `token=1`，可交 `/live` 续玩）、`tries_used`、可选 `trace/decisions/record` |
| `GET /api/v1/lineage` | `country, year(默认 1950), generations(2–5，默认 3), tries(1–5，默认 3), sex, fifth, place, faith, group, disability, orientation, caste, gender, policy, pick, sensitive, suicide, record, trace, decisions, lang, seed` | `generations[]`（每代一段 `/life` 风格的命，带 `generation`、`born_to`）、`tries_used`；无子嗣而中断时 `ended:"no_children"` |
| `GET /api/v1`、`openapi.json`、目录端点（`countries`/`causes`/`jobs`/`groups`） | 目录端点无参数 | `/api/v1`：端点清单、`lang` 20 语、条件枚举、`editions`、`sources`、`mcp`、`limits`；`openapi.json`：OpenAPI 3.1（`servers: https://1in8b.life`，Bearer）；`countries`：`count:177`、`regions`（7 区）、`countries[{iso3,name{13语},region}]`；`causes{code:{label{13语},note}}`（28）；`jobs[{id,label{13语},sector}]`（94）；`groups[{id,country,name}]`（58，35 国）与 `castes[{id,country,name}]`（IND 4、NPL 4） |

## 10. 面向 LLM 的文本化封装

### 10.1 设计原则：模型不见 key / token

- **引擎金钥**只在编排器进程（`ONEIN8B_API_KEY`、`--key-file` 或 `harness/.key`）；`llm_play.py` 的 `Redactor` 在写入 `transcript.jsonl`、`summary.json` 与 stdout 前把引擎金钥、LLM 金钥、所有 token 替换为 `[REDACTED]`。
- **封存 token** 只进 `Session.token`（会话文件）与 `Client.live` 请求体；`_strip_token()` 在响应进入 `Session.last`/观察文本前删除 `token`；`--json` 输出经 `public_json()` 再次剔除并附带 `_harness` 摘要。模型上下文只见文本观察。
- 模型只做两件事：读文本观察 → 输出一个小 JSON 行动；合法性先在本地校验，非法行动不消耗单位。

### 10.2 观察文本模板（`render_observation`，样本见 `captures/*.observation.txt` 与 `runs/smoke.turn*.txt`）

```text
=== 1in8b 人生模拟 · 文本观察 === | 第 {step} 步 | {进行中|已结束} | engine {meta.engine} | 本月已用 {used}/{quota} 单位 | 本次 {this_call} 单位 | 累计推进 {step} 步
说明: {meta.simulated}；提示: 你在本回合出生；下面是出生后到第一个决定之间的观察。   ← 提示仅在 begin 回合
【当前状态】 姓名/性别/年龄/年份/出生年/出生国/国家地区/城市/居住地(城/乡)/工作代码/工作/在工作/在上学/年收入(PPP$)/[收入全国百分位]/净财富(PPP$)/健康/幸福/知识/羁绊/教育/有伴侣/已婚/子女数/母亲/父亲/兄弟姐妹/同住家庭/身份/家里有电/有自己的住房/居住在国外/难民身份（仅渲染存在字段；未知字段追加末尾）
【自上次行动以来发生的事】 [年龄 {age}] {text}（{source}，仅带引用时） …（无事件则写“（没有新的事件文字）”）
【世界带来的事 met（历史/灾害/家里第一次有电等）】 [年龄 {age} · {year}年] {kind中文}（{kind}） | severe=…；near=…   ← 仅 met 非空时
【等待你的决定】 决定卡: {id}／问题: {question}／关于: {about}／事实: {fact}／选项（把 key 填进 choose）: - key="{key}" | {label} | 备注: {note}
【年度重心 focus（可选，填 key）】 当前: {now}／- key="{key}" | {name} | does={does}   ← now 或 options 非空时；空 options 则注明“本步 focus 没有列出选项，可省略 focus”
【支出表 sheet（可选，把 id 放进 buy 数组）】 - id="{id}" | {name} | does={does}；price_ppp={price}；can={是|否}；why={why}
【人生已结束】去世年龄: {age} | 死因: {cause中文}（{cause}） | 去世地点: {where}   ← 仅 ended；随后为【输出】结语提示，否则为【输出要求】JSON 指令
```

观察是**自包含**的：包含当前完整状态、本段新增事件与所有可选 key/id，模型无需记忆历史响应。

### 10.3 模型行动 JSON schema 与本地校验规则

模型每回合只输出一个 JSON 对象（不含解释、代码围栏）。`parse_action()` 容忍 Markdown 围栏与前后缀文字，取第一个平衡的 JSON 对象；`validate_action(resp, action)` 规则如下：

| 字段 | 模型输出类型 | 校验规则 | 失败拒绝信息（节选） |
| --- | --- | --- | --- |
| （整体） | object | 必须是 JSON 对象；`resp.ended` 为真 → 拒绝 | “这段人生已经结束，不能再行动。” |
| 未知字段 | — | 除 `choose, focus, buy, until, view` 与仅本地字段 `say, note, comment, thought, message, reason`（及 `_` 前缀）外一律拒绝 | “不认识的字段：… 可用字段：choose, focus, buy, until, view（say 仅记录，不发送）。” |
| `view` | `true`（接受 `"1"/"true"/"yes"/"on"` 或整数 1） | 只能为真值；**必须独占**，不得与 `choose/focus/buy/until` 同时出现；发送 `{"view":true}` | “view=true 只能用来看状态…不能和 choose/focus/buy/until 同时使用。” |
| `choose` | string | 非空字符串；必须存在待决 `decision`；若 `choices` 非空，必须等于某 `choices[].key`（不接受 `label`/序号/概率） | “choose='…' 不在当前选项中。可选：cur（…）；act（…）…” |
| `focus` | string | 非空字符串；当前 `focus.options` 非空；必须等于某 `options[].key` | “focus='…' 不在可选重心内。可选：study（讀書）；…” |
| `buy` | string \| string[] | 统一为数组；每个 id 必须在当前 `sheet[].id` 中；该条 `can` 不得为 `false`（`why` 写入拒绝理由） | “支出表里 'dinner' 现在不可买：錢不夠。” |
| `until` | `"decision"` \| `"year"` \| int \| 数字字符串 | 不能是 bool；`"decision"/"year"` 原样；纯数字字符串转 int；其余拒绝；≤25 年由引擎再校验 | “until 只能是 "decision"、"year" 或一个年龄数字。” |
| `say` | string | 仅本地记录（`_MODEL_ONLY_FIELDS`，见“未知字段”行），**不发送给引擎** | — |

发送前由 `Client.live_step(token, choose, focus, buy, until)` 组装 `{"token": …}` 并只附带非 `None` 字段。无待决决定不给 `choose`；无 `focus.options` 不给 `focus`；无 `sheet` 不给 `buy`。

### 10.4 拒绝反馈机制

本地校验失败或引擎返回软错误（§8.3）时，不推进、不扣单位，向模型追加：

```text
【上一步行动被拒绝，未发送给游戏、未消耗单位】
原因: choose='uni' 不在当前选项中。可选：screen（看韓劇）；sp_baseball（棒球）；…
请根据上面的观察修正，重新只输出一个合法的 JSON 对象。
```

`llm_play.py` 默认连续无效行动达 `--max-invalid 3` 次即以退出码 3 停止；期间模型历史滚动保留最近 `--context-turns 6` 个用户回合。终局时观察尾部提示“用一两句话总结这一生（仅文本，不是 JSON 行动）”，运行器以退出码 0 结束。

### 10.5 会话文件（`Session`，默认 `runs/…/session.json`）

| 字段 | 内容 | 备注 |
| --- | --- | --- |
| `version` / `created_at` / `updated_at` | `1` / ISO-8601 UTC | 会话格式与审计时间 |
| `begin` / `token` | 开局条件对象（`country, seed, lang…`） / 当前封存 token（字符串或 `null`） | `token` **敏感**，结束时置 `null` |
| `step` / `views` / `ended` | 已计费推进步数（不含 begin）/ 查看次数 / 终局标记 | 观察头部“第 N 步” |
| `last` / `meta` / `usage` | 最近响应（已去 token，含 `state/events/met/decision/focus/sheet/death`）、最近 `meta` 与 `usage` | 离线 `show`、额度与引擎版本审计 |
| `history` | `[{turn, kind:"begin"\|"step"\|"view", action?, ended, usage}]` | **不含 token**；逐回合审计轨迹 |

写入采用临时文件 + `os.replace` 原子替换；`new` 发现已有未结束会话时拒绝覆盖（需换 `--session` 或先走完）。

### 10.6 仓库实现到协议的映射

```text
LLM（仅文本）──文本观察──► llm_play.py
   ▲                        ├─ parse_action()：取第一个 JSON 对象
   │                        ├─ validate_action(session.last, action) ──失败──► render_rejection ──► LLM（0 单位）
   │                        └─ session_apply() ─► Client.live({token, choose, focus, buy, until})
   │                                               └─ POST https://1in8b.life/api/v1/live  [Bearer key，永不打印]
   │                                               ◄─ {meta,state,events,met,ended,decision,focus,sheet,usage,token'}
   │                        ┌─ session.token = token'（ended → null）；session.last = _strip_token(resp)
   └── render_observation(session.last) ◄── session.save()（原子写；token 只在 session.json）
```

| 组件 / 入口 | 协议动作 | 说明 |
| --- | --- | --- |
| `onein8b.Client._request` | 通用 HTTP + 错误解析 | 异常转 `ApiError(status, code, message, payload)`；`to_dict()` 保留 `resets/more/docs/keys` |
| `Client.live(body)` 及 `live_begin` / `live_step` / `live_view` / `live_batch` | 重试包装 + 开局体 / 单步体 / `{"token","view":true}` / `{"steps":[…]}` | 仅状态 0/502/503/504 原样重发 ≤3 次（1.5 s、4 s），业务错误不重试；条件过滤 `None`，只在给定字段时附加；`view` 0 单位且返回同 token |
| `session_new` / `session_apply` / `session_view` | begin → 建会话；校验 → 发步 → 更新；免费刷新 | 推进 `step+=1`、`view` 仅 `views+=1`、终局清空 token；拒绝抛 `ActionError`（不写 history 的 step） |
| `play.py new/step/action/view/show/status` | CLI 桥 | `new` 支持全部开局旗标与 `--begin-json`；`action` 收模型原始 JSON；`--json` 输出去 token JSON；退出码 0 成功、2 API 错误、3 本地拒绝、4 会话冲突 |
| `llm_play.py`、`prompts/system_{zh,en}.md` | 自动驱动器 + 模型系统提示 | OpenAI 兼容 `/chat/completions`；退出码 0 终局、2 致命、3 无效超限、4 配置、5 达 `--max-turns`、130 中断；`--resume` 重载会话并续写 transcript 编号；提示词规定“只输出一个 JSON 对象”、五字段 + `say`、拒绝反馈处理、终局总结、绝不发送 token/key |

### 10.7 上下文与记忆建议

- 每回合把**最新观察全文**作为 user 消息，保留最近 4–8 个回合即可（默认 6）；`state` 是全量快照、`events` 是增量，无需回放更早回合。
- 不把原始 HTTP 响应（含 token）存入对话；不把 `usage` 当游戏内信息影响角色选择（计费属于编排器策略）。
- 长程记忆（如“当时为什么这样选”）可让模型在 `say` 里写一句内心话，只落 `transcript.jsonl`、不回传引擎；分析用 `transcript.jsonl` + `session.json`，不依赖模型记忆。
- 成本控制：仅需“看一眼”用 `view`（0 单位）；开局即指定 `lang`；`until:"year"` 可放慢节奏多给决策机会，名义计费仍为每步 1 单位。

## 11. 复现与实验设计要点

| 要点 | 做法 |
| --- | --- |
| 固定输入与语言 | 记录完整 begin body（`country, sex, year/future/age, fifth, place, faith, group, disability, orientation, caste, gender, policy, pick, sensitive, suicide, seed, lang`）；同 `seed` + 同 `meta.engine` + 同 `lang` + 相同行动序列 → 相同人生；文档另注：换语言后同 seed 开局同一个人生，但细微时刻按该语言的句子走，若干年后可能分岔，跨语言对照不要假设逐事件相同 |
| 版本钉住 | 每次响应记录 `meta.engine`（如 `0.12.3`）与调用日期（UTC）；跨年复现改用研究冻结版 `engine=YYYY-MM`（记录文本限 `en/ko`；`/api/v1` 的 `editions` 当前列 `2026-11` → engine `0.9.52`，保留至 2027-11） |
| `seed` 规律 | 单条用 `seed`；`n` 条用 `seed, seed+1, …`；`/simulate` 的 run 之间按 `seed+2` 递增；省略则每次新抽，响应回报所用 seed |
| 日志 schema（JSONL，每回合一行） | `turn:int, at:ISO8601, kind:"begin"\|"step"\|"view"\|"rejected"\|"fatal", observation_text:str, action:object\|null, raw_model_text:str\|null, api_payload:object\|null, error:str\|null, ended:bool, usage:{month,used,quota,this_call}, engine, seed, run_id`（与 `llm_play._log` 一致并经 `Redactor` 脱敏；绝不记 token/key） |
| 成本与数据卫生 | 用相邻响应 `usage.used` 差值核对真实计费；开局 2 单位的条件要计入；批量与重复实验按名义值 1.15–1.3 倍预留；`too_much_work` 已计工作也消耗额度；每个实验独立 `--run-dir`/`--session`，不复用或覆盖未结束 token；分支实验显式保存各节点 token 快照（仅本地）并在分析后按需销毁 |
| 统计注意 | 模拟人生遵循真实统计但**不是预测、不是官方统计、不是真人记录**；小样本（免费 `n≤5`、`/simulate` 默认 n=30）数字粗糙，报告均值须附样本量与不确定性；多重比较与事后挑选会夸大差异；默认 15+ 内容等级且省略需关怀的行，比较条件时注意 `sensitive`/`suicide` 开关造成的内容差；`by` 分组各组人数由世界决定，非等样本 |

## 12. 合规与引用

- **署名**：展示任何结果时注明 `1in8b Engine (1in8b.life)` 并给链接；同时按数据源许可署名（UN WPP/UN DESA、UN IGME、World Bank WDI、UNDP HDR、UN DESA Migrant Stock、WHO GHE、World Happiness Report、World Bank Commodity Price Data、OECD 房价、各国统计机构；完整表见 `/api/v1` 的 `sources` 与文档 Sources 节）。
- **模拟声明**：人生按真实统计模拟，不是真实世界、真实人物、记录或预测；研究、论文、图表、产品界面都必须明说“来自模拟（含引擎版本与日期）”，不得当作测量、官方统计或预测。
- **禁止**：用答案训练/微调 AI 模型或逆向引擎与表格；复制 1 in 8 Billion 本身（名称、文本、美术、逐年生长的核心体验）或提供与之竞争的同型产品；转售 API、提供数据源服务、共用/出借/出售金钥、多地址多金钥绕过限额；批量收集并发布可下载数据集；把模拟结果说成真实统计或官方预测；用于对真实人的决定（健康、保险、信贷、雇佣、住房、迁移等）；赌博；展示需关怀内容（`sensitive`/`suicide`）时给方法或细节、当奖励/答案/评分/玩笑、面向儿童或不附求助资源；把种姓呈现为高低等级，或把跨性别/非二元人生当问题、反转或笑话。
- **金钥纪律与敏感呈现**：金钥只放服务器/本地环境变量，不进前端、日志、截图、对话、版本库，泄露或遗失立即按 §3.4 处理；默认不请求 `sensitive`/`suicide`，确需时逐行保留求助资源，以“当事人视角、无方法细节、求助与康复是常态”呈现。
- **隐私、支持与研究**：实时人生状态只在 token 里、随你保存，不在引擎；引擎仅留金钥哈希、计划、当月用量与调用种类计数（停用时删除）；MCP 的令牌与邮箱哈希按其隐私条款短期保留；beta 期服务可能变慢或短暂不可用，按“现状”提供、无担保。方法、验证、引用方式与冻结版说明见 `https://1in8b.life/en/methods/`；公共用途免费 Builder 规模向 `contact@1in8b.life` 申请；取钥 `api@1in8b.life`；一般问题 `contact@1in8b.life`。

## 13. 附录

### 13.1 `lang` 语言码（20 个）

| 码 | 语言 | 码 | 语言 | 码 | 语言 | 码 | 语言 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `en` | English（默认） | `ko` | 한국어 | `ja` | 日本語 | `zh` | 繁體中文（仅繁体） |
| `vi` | Tiếng Việt | `fr` | Français | `th` | ไทย | `es` | Español |
| `de` | Deutsch | `pt` | Português | `ru` | Русский | `tr` | Türkçe |
| `id` | Bahasa Indonesia | `it` | Italiano | `ar` | العربية | `fa` | فارسی |
| `uk` | Українська | `pl` | Polski | `hi` | हिन्दी | `cs` | Čeština |

目录 `name`/`label` 仅 13 种语言：`ko, en, ja, zh, vi, fr, th, es, de, pt, ru, tr, id`；缺失语言回退 `en`。

### 13.2 关键限额与文件清单

| 项 | 值 |
| --- | --- |
| 免费计划 | 2,000 单位/月；30 次/分；`/life` ≤5 条/次；`/simulate` ≤60 单位/次；全站免费日上限 300,000 单位/UTC 日 |
| `/live` 对局与其它维度 | 单步 `until` ≤25 年；批量 ≤10 步；token 有效期 90 天（自开局）；`/simulate` ≤4 国 × ≤6 世界、≤8 run、`at` ≤6 个年龄；`/lineage` 2–5 代、`tries` ≤5；`/person` `tries` ≤200、`age` 0–76；带 seed 调用可缓存 1 天（仍计费）；目录 ETag/304，约 60 次/分，单 IP >120 次/分 → 429 |

| 文件路径 | 说明 |
| --- | --- |
| `protocol/1in8b-text-protocol.zh-CN.md` | 本文档 |
| `protocol/openapi.json`、`protocol/reference/api-docs.{zh-hans,en}.txt` | OpenAPI 3.1 契约快照、官方说明全文快照 |
| `protocol/catalogs/{index,countries,causes,jobs,groups}.json` | 2026-12-18 实抓目录 |
| `protocol/captures/01-begin` ~ `04-ended`（`.response.json` + `.observation.txt`） | 已去 token 的真实响应与渲染观察（对应 harness 第 0/1/2/50 步） |
| `harness/onein8b.py`、`play.py`、`llm_play.py`、`prompts/system_{zh,en}.md`、`harness/tests/test_*.py` | 参考实现、模型系统提示、封装层单元测试（不在本规范修改范围） |
| `runs/smoke.*` | 冒烟运行产物（会话、观察文本；token 只在 `smoke.session.json`） |

### 13.3 术语表

| 术语 | 定义 |
| --- | --- |
| **key（金钥）/ unit（人生单位）** | 金钥为引擎 API 凭据（`k8b` + `_` + 32 hex），仅编排器持有，经 `Authorization: Bearer` 发送；单位：今天的人生 1 单位、过去年份/未来世界 2 单位；`/live` 每推进步 1、`view` 0、开局 1（或 2） |
| **token（封存令牌）** | 引擎下发的不透明字符串，封存整段人生状态与完整性；不落引擎、不进模型；每次响应更新；90 天有效；终局响应无此键 |
| **state / events / met** | 当前完整快照；自上次行动以来的文字事件 `[age, text]` 或 `[age, text, source]`；世界带来的结构化事件 `{age, year, kind, …}` |
| **decision（决定卡）** | 等待玩家做出的选择 `{id, question, about, fact, choices[{key,label,note}]}`；无则 `null`，终局键缺席；`choose` 取 `choices[].key` |
| **focus（年度重心）** | 当年生活方式取向 `{now, options[{key,name,does}]}`；`options` 可为空；`focus` 字段取 `options[].key` |
| **sheet（支出表）** | 当前可消费项数组 `[{id,name,does,price_ppp,can,why}]`；`buy` 取 `id` 数组，在 `choose` 之后、推进之前结算 |
| **policy / pick / until / view** | 默认决策策略（`auto`/`ambitious`）与按卡预设（`card:choice` 对）；推进目标 `"decision"`/`"year"`/目标年龄（≤+25 年）；`view:true` 只读（0 单位、同 token、必须独占） |
| **seed / meta.engine / 冻结版** | 种子 0–4294967295（同引擎 + 同 seed + 同 lang + 同行动 ⇒ 同一人生）；引擎版本（本文档 `0.12.3`，复现必记）；`engine=YYYY-MM` 研究冻结版（每年 5/11 月冻结、保留一年） |
