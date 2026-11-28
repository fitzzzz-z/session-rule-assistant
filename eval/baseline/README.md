# 正式基线（已冻结，只读）

此目录已放入冻结题，视为只读：

- 不得修改已冻结用例的题面、本案输入或期望结论来「适应」新提示或新编排。
- 不得覆盖 `scores.json` 或同等基线分数文件（当前尚无编排器打分结果，日后若有也不得覆盖）。
- 新口径或新提示的对照实验放到 `../candidate/`。

权威题集是 `cases.json`，共 18 题，由用户确认后的 `../candidate/pending-freeze.json` 升格而来，预期结论未改。含 U-BND-ADJ2（连堂 40+50，分段分档再加总为 1.5）以及手动扣课填 0（扣课且 hours=0）与补课（不扣且 hours=0）对照。目录占位题 U-BND-ADJ（45+45）未收入。题面说明仍保留在 `../candidate/pending-freeze.md`，作为验收痕迹，不以它覆盖基线期望。

用已验收的 calculate / refuse 硬规则复核基线期望（这不是编排器打分）：

```bash
python3 eval/baseline/check_baseline.py
```

也可：`python3 eval/candidate/check_pending_freeze.py --cases eval/baseline/cases.json`

对编排器做端到端打分。跑分结果写入 `../candidate/results/e2e-scores.json`，不得在本目录写入或覆盖 `scores.json`：

```bash
python3 eval/baseline/score_e2e.py
```
