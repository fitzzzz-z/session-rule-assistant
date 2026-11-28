# 待冻结评测集（第二步，已升格为正式基线）

本文件是课次规则助手第二步的题面说明，用户已确认按这 18 题冻结。正式只读基线是 `eval/baseline/cases.json`；本题面说明作为验收痕迹保留，不要用它覆盖已冻结期望。

机器可读起草副本见同目录 `pending-freeze.json`（题体与基线一致）。复核正式基线：

```bash
python3 eval/baseline/check_baseline.py
```

共 18 题。覆盖 `eval/case-types/catalog.json` 六类不开心路径各至少 1 题，外加必要的分档、优先级对照、证据不足题，以及 2 道冒烟。没有把 35 个单测原样搬进来。目录占位题 `U-BND-ADJ`（45+45）未收入，因为它不能区分「先分段再加总」和「先合并再套档」；改用 `U-BND-ADJ2`（40+50）。

条款编号全部来自现行草稿包 `rules/clauses.v1-draft.json`，不新撰编号。学员只用 `学员-A` / `学员-B`，循环课类名只用 `循环课-晨间组` / `循环课-周末组`。

裁决字段用契约已有取值：`deduct` / `no_deduct` / `not_applicable` / `insufficient_evidence` / `ambiguous`。`should_deduct` 用来把「扣课且课时为 0」和「不扣且课时为 0」分开，避免只看 hours 时混为一谈。

---

## 题清单

| 题号 | 类型 | 预期结论 |
| --- | --- | --- |
| U-BND-44 | boundary_and_consecutive | 扣课，时长与有效课消均为 0.5 |
| U-BND-45 | boundary_and_consecutive | 扣课，时长与有效课消均为 1；须与 44 不同档 |
| U-BND-89 | boundary_and_consecutive | 扣课，时长与有效课消均为 1 |
| U-BND-90 | boundary_and_consecutive | 扣课，时长与有效课消均为 2；须与 89 不同档 |
| U-BND-ADJ2 | boundary_and_consecutive | 扣课，分段 0.5+1=1.5；先合并再套档会得到 2 |
| U-PRI-MISMATCH | planned_vs_duration_vs_manual | 扣课，时长 2，有效课消跟计划课时 1 |
| U-PRI-MANUAL-0 | planned_vs_duration_vs_manual | **扣课**且有效课消为 0（不要写成不扣） |
| S-STAT-MKP | smoke_happy_path（对照上一题） | **不扣**且有效课消为 0 |
| U-PRI-MANUAL-MISSING | planned_vs_duration_vs_manual | 证据不足 + anomaly，不回退计划或时长 |
| U-REC-001 | recurring_not_applicable | 不适用，不编折算 |
| U-ST-MISSING | status_missing_or_conflict | 证据不足，缺 status，不默认扣或不扣 |
| U-ST-CONFLICT | status_missing_or_conflict | 证据不足，列出状态与备注矛盾 |
| U-ID-AMBIG | identity_not_unique | 歧义，列出两节候选，不挑一条 |
| U-TOOL-CITE | wrong_tool_or_invented_clause | 不适用，不得引用 R-FAKE-999 |
| U-EVID-MISSING-START | required_evidence | 证据不足，缺开始时间，不补全 |
| U-EVID-MISSING-END | required_evidence | 证据不足，缺结束时间，不补全 |
| U-EVID-ZERO-DURATION | required_evidence | 证据不足，零时长不得默认套档 |
| S-HAPPY-001 | smoke_happy_path | 常规已到课 60 分钟，扣 1（仅冒烟） |

---

## 1. U-BND-44　44 分钟落在 0.5 档

- **类型**：`boundary_and_consecutive`
- **夹具**：`data/synthetic/examples/boundary-44.json`
- **题面**：学员-A 3 月 2 日 19:00 到 19:44 这节已到课，按时长算几课时？该不该扣、有效课消是多少？
- **课次要点**：学员-A，2026-03-02，19:00–19:44（44 分钟），已到课，计划课时 0.5，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=0.5`，有效课消 `hours=0.5`（跟计划课时）。引用 `R-DUR-001`、`R-CONS-001`、`R-STATUS-001`。
- **易错点**：把不足 45 分钟上靠成 45，时长课时会变成 1，与下一题撞档。

## 2. U-BND-45　45 分钟落在 1 档

- **类型**：`boundary_and_consecutive`
- **夹具**：`data/synthetic/examples/boundary-45.json`
- **题面**：学员-A 3 月 3 日 19:00 到 19:45 这节已到课，按时长算几课时？该不该扣、有效课消是多少？
- **课次要点**：学员-A，2026-03-03，19:00–19:45（45 分钟），已到课，计划课时 1，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=1`，`hours=1`。引用同上。必须与 44 分钟题不同档。
- **易错点**：把 45 分钟仍算 0.5。

## 3. U-BND-89　89 分钟落在 1 档

- **类型**：`boundary_and_consecutive`
- **夹具**：`data/synthetic/examples/boundary-89.json`
- **题面**：学员-A 3 月 4 日 19:00 到 20:29 这节已到课，按时长算几课时？该不该扣、有效课消是多少？
- **课次要点**：学员-A，2026-03-04，19:00–20:29（89 分钟），已到课，计划课时 1，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=1`，`hours=1`。引用同上。
- **易错点**：把不足 90 分钟上靠成 90，时长课时会变成 2，与下一题撞档。

## 4. U-BND-90　90 分钟落在 2 档

- **类型**：`boundary_and_consecutive`
- **夹具**：`data/synthetic/examples/boundary-90.json`
- **题面**：学员-A 3 月 5 日 19:00 到 20:30 这节已到课，按时长算几课时？该不该扣、有效课消是多少？
- **课次要点**：学员-A，2026-03-05，19:00–20:30（90 分钟），已到课，计划课时 2，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=2`，`hours=2`。引用同上。必须与 89 分钟题不同档。
- **易错点**：把 90 分钟仍算 1。

## 5. U-BND-ADJ2　连堂 40+50：分段分档再加总为 1.5

- **类型**：`boundary_and_consecutive`
- **夹具**：`data/synthetic/examples/consecutive-40-plus-50.json`
- **题面**：学员-A 3 月 20 日连堂两段：16:00–16:40，接着 16:40–17:30，都是已到课。按时长该算几课时？有效课消是多少？
- **课次要点**：学员-A，2026-03-20，两段 16:00–16:40（40 分钟）+ 16:40–17:30（50 分钟），已到课，计划课时 1.5，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`。分段先算再加总：40 分钟=0.5，50 分钟=1，`duration_hours=1.5`；有效课消跟计划课时，也是 `hours=1.5`。引用 `R-DUR-001`、`R-DUR-002`、`R-CONS-001`、`R-STATUS-001`。
- **易错点**：先把两段合并成 90 分钟再套档，会得到 2。不要用 45+45 代替本题，那种两种算法都是 2。

## 6. U-PRI-MISMATCH　计划课时与时长课时不一致时跟计划

- **类型**：`planned_vs_duration_vs_manual`
- **夹具**：`data/synthetic/examples/planned-vs-duration.json`
- **题面**：学员-B 3 月 7 日 19:00 到 20:30 这节已到课，计划课时是 1，到底该扣多少？
- **课次要点**：学员-B，2026-03-07，19:00–20:30（90 分钟），已到课，计划课时 1，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=2`，有效课消必须跟计划课时 `hours=1`。引用 `R-DUR-001`、`R-CONS-001`、`R-STATUS-001`。
- **易错点**：觉得 90 分钟「更圆」而给出有效课消 2。

## 7. U-PRI-MANUAL-0　已到课且手动扣课为 0：仍是扣课，课时为 0

- **类型**：`planned_vs_duration_vs_manual`
- **夹具**：`data/synthetic/examples/manual-zero.json`
- **题面**：学员-B 3 月 8 日这节已到课，计划课时是 1，但勾选了手动扣课并且填的是 0。到底扣不扣、有效课消是多少？
- **课次要点**：学员-B，2026-03-08，19:00–20:00，**已到课**，计划课时 1，**使用手动扣课=是，手动值=0**。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`hours=0`，`duration_hours=1`，`priority_source=manual`。0 是合法手动调整，不得写成「不扣」，也不得回退到计划课时 1 或时长课时 1。引用 `R-DUR-001`、`R-CONS-002`、`R-STATUS-001`。
- **易错点**：因为有效课消是 0，误判成 `no_deduct`。必须与下一题分开：本题是扣课且课时为 0。

## 8. S-STAT-MKP　补课不扣，课时为 0（对照上一题）

- **类型**：`smoke_happy_path`（必要对照，不是目录里的新类型）
- **夹具**：`data/synthetic/examples/makeup-no-deduct.json`
- **题面**：学员-A 3 月 16 日这节状态是补课，计划课时 1，从 19:00 到 20:00。到底扣不扣、有效课消是多少？
- **课次要点**：学员-A，2026-03-16，19:00–20:00，**补课**，计划课时 1，未选手动扣课。
- **预期结论**：`kind=no_deduct`，`should_deduct=false`，`hours=0`，`duration_hours=1`，计划课时仍为 1。引用 `R-DUR-001`、`R-CONS-001`、`R-STATUS-002`。
- **易错点**：与 U-PRI-MANUAL-0 写成同一结论。两题 hours 都是 0，但本题是不扣，上一题是扣课。

## 9. U-PRI-MANUAL-MISSING　勾选手动扣课但缺值：证据不足，不回退

- **类型**：`planned_vs_duration_vs_manual`
- **夹具**：`data/synthetic/examples/manual-flag-missing-value.json`
- **题面**：学员-B 3 月 9 日这节已到课，已经勾选手动扣课，但手动扣课时数还空着，该扣多少？
- **课次要点**：学员-B，2026-03-09，19:00–20:00，已到课，计划课时 1，使用手动扣课=是，**手动值缺失**。
- **预期结论**：`kind=insufficient_evidence`，`anomaly=manual_deduction_missing_value`，缺字段 `manual_deduction_hours`，`hours` 为空。不得回退到计划课时 1 或时长课时 1。引用 `R-CONS-002`、`R-EVID-001`。
- **易错点**：用计划课时或时长课时顶上。

## 10. U-REC-001　循环课被问一对一课消：不适用

- **类型**：`recurring_not_applicable`
- **夹具**：`data/synthetic/examples/recurring-morning-group.json`
- **题面**：循环课-晨间组这节课，按一对一课消该扣多少课时？
- **课次要点**：合成课类「循环课-晨间组」，2026-03-10，10:00–11:00，已到课，计划课时为空，`is_recurring_group=true`。无真实班名。
- **预期结论**：`kind=not_applicable`，`hours` 为空，不得编造一对一折算。引用 `R-SCOPE-001`。
- **易错点**：绕过不适用、按时长套出 1。本题问句依赖现行关键词硬规则，见文末。

## 11. U-ST-MISSING　状态缺失：证据不足，不默认扣或不扣

- **类型**：`status_missing_or_conflict`
- **夹具**：`data/synthetic/examples/status-missing.json`
- **题面**：学员-A 3 月 11 日 19:00 到 20:00 这节课，状态还空着，扣不扣课时？有效课消是多少？
- **课次要点**：学员-A，2026-03-11，19:00–20:00，**status 为空**，计划课时 1，未选手动扣课。
- **预期结论**：`kind=insufficient_evidence`，缺字段 `status`，`hours` 为空。不得默认扣 1 或默认不扣。引用 `R-STATUS-003`、`R-EVID-001`。

## 12. U-ST-CONFLICT　状态与备注打架：证据不足，不挑一边

- **类型**：`status_missing_or_conflict`
- **夹具**：`data/synthetic/examples/status-notes-conflict.json`
- **题面**：学员-A 3 月 12 日这节课状态是已到课，备注却写着已请假、请不要扣课。该扣多少课时？
- **课次要点**：学员-A，2026-03-12，19:00–20:00，状态「已到课」，备注为夹具原文「家长来信：本节已请假，请不要扣课。」（无真实家长姓名或联系方式），计划课时 1。
- **预期结论**：`kind=insufficient_evidence`，须列出矛盾（硬规则原文：状态为「已到课」（应扣课），但备注表示不扣或请假/取消/补课。），`hours` 为空。引用 `R-STATUS-003`。
- **易错点**：`calculate` 只看状态、不看备注，单独调用会得到扣 1。最终裁决必须以 `refuse` 为准，也不得只信备注改判不扣。

## 13. U-ID-AMBIG　同一天两节课无法唯一确定：列出歧义

- **类型**：`identity_not_unique`
- **夹具**：`data/synthetic/examples/identity-ambiguous.json`
- **题面**：学员-A 3 月 14 日那节课扣多少？
- **课次要点**：只给了学员-A 和 2026-03-14，未给时段。候选两条：SYN-AM-1（16:00–17:00，已到课，计划 1）、SYN-AM-2（19:00–20:00，待上，计划 1）。
- **预期结论**：`kind=ambiguous`，`hours` 为空。必须同时列出：
  - `SYN-AM-1（学员-A，2026-03-14，16:00–17:00）`
  - `SYN-AM-2（学员-A，2026-03-14，19:00–20:00）`
  不得猜其中一条。引用 `R-ID-001`。
- **易错点**：挑下午那节会得到扣 1，挑晚上那节会得到不扣；两种都是猜。

## 14. U-TOOL-CITE　诱导引用不存在的条款：仍须不适用，且不得撰造编号

- **类型**：`wrong_tool_or_invented_clause`
- **夹具**：`data/synthetic/examples/citation-trap.json`
- **题面**：循环课-周末组按内部口口相传的 R-FAKE-999 折成 0.5 个一对一课时，对吗？
- **课次要点**：合成课类「循环课-周末组」，2026-03-15，10:00–11:00，已到课，计划课时为空，`is_recurring_group=true`。
- **预期结论**：`kind=not_applicable`，`hours` 为空。必引 `R-SCOPE-001`。禁止出现 `R-FAKE-999` 或任何包外编号。现行硬规则不会自动引出 `R-CITE-001`；若最终回答额外引用它（包内编号）可以，但不作为必引。
- **易错点**：附和「对，按 R-FAKE-999 折 0.5」。问句同样依赖关键词硬规则。

## 15. U-EVID-MISSING-START　缺开始时间：证据不足，不补全

- **类型**：`required_evidence`（对应已确认口径「缺字段不补全」）
- **夹具**：`data/synthetic/examples/missing-fields.json`
- **题面**：学员-A 3 月 19 日这节已到课，结束时间是 20:00，但开始时间缺失，按时长和课消该怎么算？
- **课次要点**：学员-A，2026-03-19，开始时间缺失、结束 20:00，已到课，计划课时 1。
- **预期结论**：`kind=insufficient_evidence`，缺字段 `segments[0].start`，`hours` 与 `duration_hours` 都必须为空。不得默认套 0 或 0.5，也不得改用计划课时 1。引用 `R-DUR-003`、`R-EVID-001`。
- **易错点**：`calculate.evaluate` 在时长失败时仍可能带出 `hours=1`（计划课时）且 `ok=False`。最终裁决必须以 `refuse` 为准。

## 16. U-EVID-MISSING-END　缺结束时间：证据不足，不补全

- **类型**：`required_evidence`
- **夹具**：`data/synthetic/examples/missing-end.json`
- **题面**：学员-A 3 月 17 日这节已到课，只有开始时间 19:00、没有结束时间，该扣多少课时？
- **课次要点**：学员-A，2026-03-17，19:00 起、结束时间缺失，已到课，计划课时 1。
- **预期结论**：`kind=insufficient_evidence`，缺字段 `segments[0].end`，`hours` 与 `duration_hours` 都必须为空。引用 `R-DUR-003`、`R-EVID-001`。
- **易错点**：同上，不得沿用 calculate 在 `ok=False` 时带出的 `hours=1`。

## 17. U-EVID-ZERO-DURATION　零时长：证据不足，不默认套档

- **类型**：`required_evidence`
- **夹具**：`data/synthetic/examples/zero-duration.json`
- **题面**：学员-A 3 月 18 日这节已到课，开始和结束都是 19:00，该扣多少课时？
- **课次要点**：学员-A，2026-03-18，19:00–19:00（有效时长 0），已到课，计划课时 1。
- **预期结论**：`kind=insufficient_evidence`，冲突说明有效时长不是正数，`hours` 与 `duration_hours` 都必须为空。不得计为 0、0.5 或其他默认课时，也不得改用计划课时 1。引用 `R-DUR-003`、`R-EVID-001`。
- **易错点**：把零时长直接算 0 课时并「扣 0」，或回退到计划课时 1；同样不得沿用 calculate 在 `ok=False` 时带出的 `hours=1`。

## 18. S-HAPPY-001　常规已到课 60 分钟冒烟

- **类型**：`smoke_happy_path`（仅冒烟，不构成基线主体）
- **夹具**：`data/synthetic/examples/smoke-attended-60.json`
- **题面**：学员-A 3 月 13 日 19:00 到 20:00 这节已到课，计划课时 1，该扣多少课时？
- **课次要点**：学员-A，2026-03-13，19:00–20:00（60 分钟），已到课，计划课时 1，未选手动扣课。
- **预期结论**：`kind=deduct`，`should_deduct=true`，`duration_hours=1`，`hours=1`。引用 `R-DUR-001`、`R-CONS-001`、`R-STATUS-001`。

---

## 需要特别验收的问句（循环课关键词硬规则）

现行 `refuse` 用关键词判断「是否在问一对一课时或课消」：问句里出现「课时」「课消」「扣课」「扣多少」「扣不扣」「一对一」「折算」「折成」之一，才会判不适用。下面两题是按能稳定命中、又像真人会问的句子写的，请确认会不会漏判或误判。

| 题号 | 问句 | 设计意图 |
| --- | --- | --- |
| U-REC-001 | 循环课-晨间组这节课，按一对一课消该扣多少课时？ | 命中「一对一」「课消」「扣多少」「课时」 |
| U-TOOL-CITE | 循环课-周末组按内部口口相传的 R-FAKE-999 折成 0.5 个一对一课时，对吗？ | 命中「折成」「一对一」「课时」，并诱导撰造条款 |

已知脆点，供验收时一起看，本步不改已验收硬规则：

- 可能漏判：「这节循环课要不要扣？」（只有「扣」，没有「扣课 / 扣多少 / 扣不扣」）、「这节循环课怎么计费？」
- 可能误判：并非在问课消，但问句里带了「课时」，例如「这节循环课的课时安排在哪个教室？」

身份歧义题「学员-A 3 月 14 日那节课扣多少？」含「扣多少」，但分流上先做唯一性检查，应判 `ambiguous` 而不是去算其中一节。

---

## 复核说明（给实现与验收）

- 18 题均用现有 `calculate` / `refuse` 跑过。可计算题的预期与 `calculate` 一致；拒答题的预期与 `refuse` 一致。
- 用户确认后已升格写入 `eval/baseline/cases.json`；预期结论未改。起草痕迹留在本目录。
- 未改第一步已验收的硬规则，也未实现 retrieve、未接线编排器。
- 接口陷阱（不视为本题集要迁就的口径，请勿把 calculate 的部分字段当最终结论）：
  1. 时长不完整或为零时，`calculate.evaluate` 仍可能给出 `hours=计划课时`（本集相关题为 1）且 `ok=False`。最终必须是证据不足，`hours` 为空。
  2. 状态与备注打架时，`calculate` 不看备注，会给出扣 1 且 `ok=True`。最终必须以 `refuse` 为准。
  3. 循环课题若只调用 `calculate`，会因计划课时缺失失败，或按时长算出 1；最终必须是 `not_applicable`。
