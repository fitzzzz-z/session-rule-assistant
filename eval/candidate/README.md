# 候选

新条款版本、新提示、新编排实现的试验放这里。可以有自己的跑分输出，但不能写回 `../baseline/`。

第二步待验收题集已升格为正式基线（`../baseline/cases.json`），下列文件作为起草与验收痕迹保留，不要用它们覆盖已冻结期望：

- `pending-freeze.md`：用户已看过的题面、课次要点与预期结论说明
- `pending-freeze.json`：升格前的机器可读副本（题体与基线一致）
- `check_pending_freeze.py`：用 calculate / refuse 硬规则复核题集；基线请优先跑 `../baseline/check_baseline.py`
