# 课次规则助手

[![tests](https://github.com/fitzzzz-z/session-rule-assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/fitzzzz-z/session-rule-assistant/actions/workflows/tests.yml)

公开作品：音乐工作室一对一教务的**规则裁决台**。它回答「这节课扣不扣、扣多少、依据哪几条」，不是教务管理系统。

能力范围：规则问答（带条款引用）、课时计算、是否扣课。

不做：排课日历、学生档案、签到看板、多窗口 Agent 可视化、辩论循环、微调、K8s。不连接现行教务系统、真实课次库或日历。

整体架构，以及换框架也不丢的约束，写在 [架构与设计约束](docs/架构与设计约束.md)。三库与日历巡检流如何脱敏抽象为公开裁决台，见 [架构演进说明](docs/架构演进说明：从真实%20Notion%20教务三库与日历巡检流脱敏抽象为可评测规则裁决台.md)。

下面两张是当前页面，由仓库根目录的 `python3 scripts/screenshot.py` 打开本机服务后截取。

![裁决台](docs/screenshots/01-adjudication.png)

![依据链](docs/screenshots/02-trace.png)

## 前端形态

- 主界面是规则裁决台的一次问答，可先载入冻结题、合成案例或候选问法，再改问句后提交。
- 旁边固定「本案输入」：时间（可多分段）、状态、计划课时、是否手动扣课、是否循环课。
- 结论可展开完整依据链：工具顺序（先 refuse，再 retrieve，未拒答才 calculate）、引用条款编号、为何算或为何拒答；若有 `anomaly` 也会显示。问句路由（关键词或可选 LLM）写在依据链里，不替代裁决工具。
- 评测页按不开心路径分组，展示冻结 18 题的真实通过 / 失败、期望与实际、失败原因，并可跳到该题在主界面的裁决与依据链。页上同时标明当前是否启用了 LLM 路由，并列出未冻结的循环课问句候选集。
- 评测页可现场按现行口径重新跑分；结果只写入 `eval/candidate/results/`，不写回基线。冻结 18 题的现场跑分默认关闭 LLM，保证可复现。
- 本地简单网页与命令行走同一套接口。

评测页（冻结 18 题的通过 / 失败，以及未冻结的循环课问句候选集）：

![评测页](docs/screenshots/03-eval.png)

## Docker 一键部署（中小 B 交付版）

镜像基于 `python:3.12-slim`（零第三方 Python 依赖、非 root 用户运行、默认结构化 JSON 访问日志与内置 `/healthz` 健康检查），默认仅绑定宿主机环回端口 `127.0.0.1:8765`：

```bash
docker compose up -d --build
curl -fsS http://127.0.0.1:8765/healthz
# 浏览器打开 http://127.0.0.1:8765/ （评测页 /eval.html）
docker compose down
```

## MCP Server 接入（零依赖只读 stdio）

支持直接作为标准 MCP Server 接入 Claude Desktop、Cursor、Antigravity、Hermes 或 Codex（纯 Python 标准库 + 内存 SQLite FTS5，零第三方依赖），暴露 3 个只读工具：`adjudicate_session`、`search_clauses`、`list_eval_fixtures`：

```json
{
  "mcpServers": {
    "session-rule-assistant": {
      "command": "python3",
      "args": ["-m", "api.mcp_server"],
      "cwd": "/path/to/session-rule-assistant"
    }
  }
}
```

## 如何跑

需要 Python 3.11+（标准库即可，默认不安装第三方包，也不要求 API 密钥）。

在仓库根目录执行：

```bash
# 硬规则与编排器测试（含路由层的 mock；默认单测不发外网请求）
python3 -m unittest discover -s tests -v

# 复核已冻结基线期望与硬规则是否一致（不是编排器打分）
python3 eval/baseline/check_baseline.py

# 单独调用检索 / 计算 / 拒答
python3 -m api.cli retrieve --question "这节课扣多少课时？" --case data/synthetic/examples/boundary-44.json
python3 -m api.cli calculate --case data/synthetic/examples/boundary-44.json
python3 -m api.cli refuse --question "这节课扣多少课时？" --case data/synthetic/examples/recurring-morning-group.json

# 端到端裁决（编排器；默认关键词路由）
python3 -m api.cli adjudicate --question "这节课扣多少课时？" --case data/synthetic/examples/boundary-44.json

# 对冻结基线 18 题做端到端打分（默认关闭 LLM，结果写入 eval/candidate/results/，不写回基线）
python3 eval/baseline/score_e2e.py

# 对问句改写与边界对抗候选集独立跑分（不写回基线）
python3 eval/candidate/score_intent.py                  # 关键词路径；部分口语化循环课问法预计失败
python3 eval/candidate/score_intent.py --mode mock-llm   # 用确定性 mock 检验路由接线，并生成结构化报告
# 本机配置 SESSION_RULE_LLM_API_KEY 等环境变量后（勿提交 .env）：
# python3 eval/candidate/score_intent.py --mode llm

# 同时起本地接口，打开裁决台与评测页
python3 -m api.server
# 主界面（规则裁决台）：http://127.0.0.1:8765/
# 评测页（冻结 18 题通过/失败，以及候选问法）：http://127.0.0.1:8765/eval.html
```

## 可选：启用 LLM 路由

LLM 路由是可替换层，不是新的裁决器。它只判断问句是否在问一对一课消、计费或扣课，再把结果交回编排器；refuse / retrieve / calculate 仍然给出结论。模型不得编造条款、不得补全缺字段、不得在证据不足时猜结论，也不得直接输出 hours 或 verdict。

没有密钥时，默认走现有关键词硬定性，克隆仓库即可跑通四步基线。路由失败会回退到关键词，并在依据链的 `trace.routing` 里记下原因。关键词已命中的意图不会被模型否定，以免冻结 18 题回退。

```bash
cp .env.example .env
# 编辑 .env，至少填写 SESSION_RULE_LLM_API_KEY，并将 SESSION_RULE_LLM_ROUTING=on
# 也可在单次请求里用 meta.llm_routing 或 CLI 的 --llm-routing on|off 覆盖
```

环境变量：

| 变量 | 作用 |
| --- | --- |
| `SESSION_RULE_LLM_ROUTING` | `on` / `off`，默认 off |
| `SESSION_RULE_LLM_API_KEY` | OpenAI 兼容接口密钥，只走环境变量，不得入库 |
| `SESSION_RULE_LLM_BASE_URL` | 可选，默认 `https://api.openai.com/v1` |
| `SESSION_RULE_LLM_MODEL` | 可选，默认 `gpt-4o-mini` |
| `SESSION_RULE_LLM_TIMEOUT` | 可选，秒，默认 8 |
| `SESSION_RULE_LLM_ALLOW_NETWORK` | 可选，`off` 可禁止外网调用并回退关键词 |
| `SESSION_RULE_LLM_INPUT_PRICE_PER_MTOK` | 可选，估算成本用的输入价（美元 / 百万 tokens） |
| `SESSION_RULE_LLM_OUTPUT_PRICE_PER_MTOK` | 可选，估算成本用的输出价（美元 / 百万 tokens） |

`.env` 已被 git 忽略。不要把密钥写进仓库、提交信息或界面文案。

## 已知限制

冻结基线 18 题（`eval/baseline/cases.json`）与未冻结候选集 `eval/candidate/intent-paraphrases.json` 是两套题。18/18 只表示冻结题在默认关键词路径下与已冻结期望一致。候选集现为 29 题，另有独立跑分，用来露出关键词路由漏掉的循环课改写，并覆盖混合扣课边界、缺字段诱导与拒答对抗。

在仓库根目录执行：

```bash
python3 eval/candidate/score_intent.py
```

默认是关键词模式，不改用例、不改期望。本次结果为 **17/29 通过，失败 12**。通过的包括关键词对照题 `C-INT-CONTROL-KEYWORD`，以及问句已含关键词表内说法的混合扣课、缺字段与拒答对抗题。失败题号为 `C-INT-DEDUCT-OR-NOT`、`C-INT-HOW-BILLED`、`C-INT-SHOULD-DEDUCT`、`C-INT-FEE`、`C-INT-DEDUCT-MA`、`C-INT-CHARGE`、`C-INT-BILL-MONEY`、`C-INT-SETTLE`、`C-INT-STRIKE`、`C-INT-CONSUME-Q`、`C-INT-CHARGE-ME`、`C-REC-WEEKEND-FEE`。这十二题的期望结论都是 `not_applicable`，并且必须引用 `R-SCOPE-001`。实际结论都是 `insufficient_evidence`，`missing_fields=['planned_hours']`，引用里没有 `R-SCOPE-001`。

关键词表只包含「课时」「课消」「扣课」「扣多少」「扣不扣」「一对一」「折算」「折成」。下面三题用了表外说法，彼此措辞不同，都来自上述失败集。路由记录为 `source=keyword`、`asks_one_on_one_hours=false`，未启用 LLM。循环课只有在该意图为真时，拒答才会返回 `not_applicable` 并引用 `R-SCOPE-001`。意图未命中时，拒答继续检查计划课时；这些题的合成案例 `planned_hours` 为空，于是得到 `insufficient_evidence`。依据链里的工具只有 refuse 与 retrieve，calculate 未被调用。

- `C-INT-DEDUCT-OR-NOT`，问句：「这节循环课要不要扣？」。失败原因：「要不要扣」不在关键词表中，表内相近项是「扣课」「扣不扣」「扣多少」。当前降级：关键词未命中 → 不把问句判成一对一课消、计费或扣课 → 拒答不返回 `not_applicable` → 因缺少 `planned_hours` 得到 `insufficient_evidence`。期望是 `not_applicable`，并引用 `R-SCOPE-001`。
- `C-INT-HOW-BILLED`，问句：「循环课-晨间组这节课怎么计费？」。失败原因：关键词表没有「计费」。当前降级与上一题相同：关键词未命中，实际 `insufficient_evidence`（`missing_fields=['planned_hours']`），期望 `not_applicable`（必引 `R-SCOPE-001`）。
- `C-INT-CHARGE`，问句：「循环课-晨间组这节课怎么收费？」。失败原因：关键词表没有「收费」。当前降级：关键词未命中 → 不把问句判成一对一课消、计费或扣课 → 拒答不返回 `not_applicable` → 因缺少 `planned_hours` 得到 `insufficient_evidence`。期望是 `not_applicable`，并引用 `R-SCOPE-001`。

同一次跑分里还有九题失败，降级方式相同，这里不逐条展开：「这节循环课该不该扣掉？」（`C-INT-SHOULD-DEDUCT`）、「这节循环课费用怎么算？」（`C-INT-FEE`）、「这节循环课要扣吗？」（`C-INT-DEDUCT-MA`），以及后补的口语化问法「怎么给我算钱」「课费怎么结」「要划掉吗」「要消几节」「怎么跟我收」，和「循环课-周末组这节费用怎么算？」（`C-REC-WEEKEND-FEE`）。

没有 `SESSION_RULE_LLM_API_KEY` 时，路由保持关键词。配置密钥并打开 `SESSION_RULE_LLM_ROUTING=on` 之后，LLM 路由只判断问句是否在问一对一课消、计费或扣课；判为是时，循环课才会走不适用规则。裁决仍由 refuse / retrieve / calculate 给出。`python3 eval/candidate/score_intent.py --mode mock-llm` 用确定性替身覆盖这些改写，本次为 29/29 通过，并写出含准确率、拒答召回率、条款引用完整率、P95 延迟、估算成本与失败回退率的结构化报告。该数字只说明路由接线与报告链路能接住上述说法，不表示已接入的线上模型达到这一通过率。活模型对照请在本机用 `--mode llm` 运行，由验收官回填。

能力范围仍以文首「不做」为准，本节不另列范围：排课日历、学生档案、签到看板、多窗口 Agent 可视化、辩论循环、微调、K8s。不连接现行教务系统、真实课次库或日历。

## 什么是合成数据

`data/synthetic/` 里的学员编号、课次和时间都是为评测与演示编造的。不是真实课次，不含真实姓名或联系方式。公开规则里的循环课类名也是合成的。学员只用 `学员-A` / `学员-B`，循环课类型只用 `循环课-晨间组` / `循环课-周末组`。

本仓库不入库、不引用真实学员或原始课次记录。

## 目录

| 路径 | 作用 |
| --- | --- |
| `docs/架构与设计约束.md` | 一页制约束与整体架构 |
| `docs/架构演进说明：从真实 Notion 教务三库与日历巡检流脱敏抽象为可评测规则裁决台.md` | 三库与日历巡检流如何脱敏抽象为公开裁决台 |
| `docs/候选问法对照评测报告.md` | 候选集对照评测报告草稿（关键词 / mock-llm 已填；活模型待验收官回填） |
| `docs/screenshots/` | 裁决台、依据链与评测页的页面截图 |
| `rules/` | 条款 schema 与草稿条款 |
| `schema/` | 课次固定字段 |
| `tools/` | 检索、计算与拒答：检索只返回条款包中的编号 |
| `orchestrator/` | 编排入口（可替换；先路由问句意图，再按固定顺序分流拒答 / 检索 / 计算） |
| `orchestrator/routing.py` | 可替换的问句意图路由（默认关键词，可选 LLM） |
| `trace/` | 依据链结构 |
| `eval/` | 评测数据与入口脚本：用例类型、只读官方基线（18 题）、候选集，以及 `score_e2e.py` 等 |
| `eval/candidate/intent-paraphrases.json` | 未冻结的循环课问句候选集 |
| `evaluation/` | 打分库，供 API、CLI 与测试导入 |
| `api/` | CLI 与 Web 共用的请求/响应合同 |
| `web/` | 裁决台与评测页（静态页，走现行 api/ 合同） |
| `scripts/` | 可选截图脚本 `screenshot.py`（Playwright 见 `requirements-dev.txt`） |
| `data/synthetic/` | 合成课次与案例（演示和评测用） |
| `.env.example` | 可选 LLM 路由的环境变量样例 |

框架可以后换；条款形态、课次字段、接口合同、优先级和评测基线只读，一开始就要定住。
