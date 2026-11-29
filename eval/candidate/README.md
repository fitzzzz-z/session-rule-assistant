# 候选

新条款版本、新提示、新编排实现的试验放这里。可以有自己的跑分输出，但不能写回 `../baseline/`。

第二步待验收题集已升格为正式基线（`../baseline/cases.json`），下列文件作为起草与验收痕迹保留，不要用它们覆盖已冻结期望：

- `pending-freeze.md`：用户已看过的题面、课次要点与预期结论说明
- `pending-freeze.json`：升格前的机器可读副本（题体与基线一致）
- `check_pending_freeze.py`：用 calculate / refuse 硬规则复核题集；基线请优先跑 `../baseline/check_baseline.py`

第五步起增加问句改写与边界对抗候选集，用于检验可替换的自然语言路由，并覆盖口语化改写、混合扣课边界、缺字段诱导、拒答对抗与循环课不适用。不得写回基线，也不得改已冻结期望。全部为合成数据。

- `intent-paraphrases.json`：25–30 题（当前 29 题），保留原有题号并延伸；含关键词对照题
- `score_intent.py`：独立跑分，写入 `results/intent-scores.json`，并同时写出结构化指标 `results/intent-metrics.json` 与报告 `results/intent-report.md`（准确率、拒答召回率、条款引用完整率、P95 延迟、估算成本、失败回退率）

```bash
python3 eval/candidate/score_intent.py                 # 默认关键词；部分口语化循环课问法预计失败
python3 eval/candidate/score_intent.py --mode mock-llm # 确定性 mock，验证路由接线与报告生成链路
# 本机配好环境变量后再跑活模型（不要提交 .env）：
# SESSION_RULE_LLM_ROUTING=on
# SESSION_RULE_LLM_API_KEY=...
# 可选：SESSION_RULE_LLM_BASE_URL、SESSION_RULE_LLM_MODEL
# 可选成本口径：SESSION_RULE_LLM_INPUT_PRICE_PER_MTOK、SESSION_RULE_LLM_OUTPUT_PRICE_PER_MTOK
python3 eval/candidate/score_intent.py --mode llm
```

`mock-llm` 只证明接线，不当活模型成绩。
