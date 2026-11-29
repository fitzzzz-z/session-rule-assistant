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
