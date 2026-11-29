# 课次规则助手

公开作品：音乐工作室一对一教务的**规则裁决台**。它回答「这节课扣不扣、扣多少、依据哪几条」，不是教务管理系统。

能力范围：规则问答（带条款引用）、课时计算、是否扣课。

不做：排课日历、学生档案、签到看板、多窗口 Agent 可视化、辩论循环、微调、K8s。不连接现行教务系统、真实课次库或日历。

## 前端形态

- 主界面是规则裁决台的一次问答，可先载入冻结题或合成案例，再改问句后提交。
- 旁边固定「本案输入」：时间（可多分段）、状态、计划课时、是否手动扣课、是否循环课。
- 结论可展开完整依据链：工具顺序（先 refuse，再 retrieve，未拒答才 calculate）、引用条款编号、为何算或为何拒答；若有 `anomaly` 也会显示。
- 评测页按不开心路径分组，展示冻结 18 题的真实通过 / 失败、期望与实际、失败原因，并可跳到该题在主界面的裁决与依据链。
- 评测页可现场按现行口径重新跑分；结果只写入 `eval/candidate/results/`，不写回基线。
- 本地简单网页与命令行走同一套接口。

## 如何跑

需要 Python 3.11+（标准库即可）。

```bash
cd /workspace/session-rule-assistant

# 硬规则测试（计算与拒答；不需要额外依赖）
python3 -m unittest discover -s tests -v

# 复核已冻结基线期望与硬规则是否一致（不是编排器打分）
python3 eval/baseline/check_baseline.py

# 单独调用检索 / 计算 / 拒答
python3 -m api.cli retrieve --question "这节课扣多少课时？" --case data/synthetic/examples/boundary-44.json
python3 -m api.cli calculate --case data/synthetic/examples/boundary-44.json
python3 -m api.cli refuse --question "这节课扣多少课时？" --case data/synthetic/examples/recurring-morning-group.json

# 端到端裁决（编排器）
python3 -m api.cli adjudicate --question "这节课扣多少课时？" --case data/synthetic/examples/boundary-44.json

# 对冻结基线 18 题做端到端打分（结果写入 eval/candidate/results/，不写回基线）
python3 eval/baseline/score_e2e.py

# 同时起本地接口，打开裁决台与评测页
python3 -m api.server
# 主界面（规则裁决台）：http://127.0.0.1:8765/
# 评测页（冻结 18 题通过/失败）：http://127.0.0.1:8765/eval.html
# 评测页也可点「按现行口径重新跑分」，写入 eval/candidate/results/e2e-scores.json
```

## 什么是合成数据

`data/synthetic/` 里的学员编号、课次和时间都是为评测与演示编造的。不是真实课次，不含真实姓名或联系方式。公开规则里的循环课类名也是合成的。

本仓库不入库、不引用真实学员或原始课次记录。

## 目录

| 路径 | 作用 |
| --- | --- |
| `docs/架构与设计约束.md` | 一页制约束与整体架构 |
| `rules/` | 条款 schema 与草稿条款 |
| `schema/` | 课次固定字段 |
| `tools/` | 检索、计算与拒答：检索只返回条款包中的编号 |
| `orchestrator/` | 编排入口（可替换；按固定顺序分流拒答 / 检索 / 计算） |
| `trace/` | 依据链结构 |
| `eval/` | 评测用例类型与已冻结基线（只读，18 题） |
| `api/` | CLI 与 Web 共用的请求/响应合同 |
| `web/` | 裁决台与评测页（静态页，走现行 api/ 合同） |
| `data/synthetic/` | 合成课次与案例（演示和评测用） |

框架可以后换；条款形态、课次字段、接口合同、优先级和评测基线只读，一开始就要定住。
