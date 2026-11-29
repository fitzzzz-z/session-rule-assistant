# 评测

正式基线在 `baseline/`，已冻结 18 题，只读。权威期望见 `baseline/cases.json`。新口径、新提示、试验跑分只进 `candidate/`，不得改冻结题，也不得覆盖基线分数文件。

用例类型目录见 `case-types/catalog.json`。开心路径只做冒烟，不开心路径才是主体。

用硬规则复核基线期望（不是编排器打分）：

```bash
python3 eval/baseline/check_baseline.py
```

对冻结基线做端到端裁决打分（结果写入 `candidate/results/`，不得写回 `baseline/`）：

```bash
python3 eval/baseline/score_e2e.py
```

评测页走 `GET /api/eval/summary`：读取 `candidate/results/e2e-scores.json`（若有）并对照冻结基线期望。也可在评测页或通过 `POST /api/eval/score` 按现行口径重新跑分，结果只写入候选目录，不得写回 `baseline/`。

问句改写与边界对抗是未冻结候选集，用来检验可替换的意图路由，并覆盖口语化改写、混合扣课边界、缺字段诱导、拒答对抗与循环课不适用，不改冻结 18 题的期望：

```bash
python3 eval/candidate/score_intent.py                 # 关键词路径；部分改写题预计失败
python3 eval/candidate/score_intent.py --mode mock-llm # 确定性 mock，用于验证路由层与报告链路
python3 eval/candidate/score_intent.py --mode llm      # 使用环境变量中的可选密钥（本机配置，勿入库）
```

结果写入 `candidate/results/intent-scores.json`，结构化指标与报告写入 `intent-metrics.json`、`intent-report.md`。评测页也会列出该候选集，并标明当前是否启用了 LLM 路由。`mock-llm` 只证明接线，不当活模型成绩。
