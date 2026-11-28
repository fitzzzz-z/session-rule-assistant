# 评测

正式基线在 `baseline/`，已冻结 18 题，只读。权威期望见 `baseline/cases.json`。新口径、新提示、试验跑分只进 `candidate/`，不得改冻结题，也不得覆盖基线分数文件。

用例类型目录见 `case-types/catalog.json`。开心路径只做冒烟，不开心路径才是主体。

用硬规则复核基线期望（不是编排器打分）：

```bash
python3 eval/baseline/check_baseline.py
```

当前没有可执行的编排器打分器；`evaluation/summary.py` 只给评测页提供占位汇总。
