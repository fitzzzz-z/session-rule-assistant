const $ = (id) => document.getElementById(id);

function emptyToNull(value) {
  if (value === undefined || value === null) return null;
  const text = String(value).trim();
  return text === "" ? null : text;
}

function buildCase() {
  const segments = [];
  const s1 = emptyToNull($("start1").value);
  const e1 = emptyToNull($("end1").value);
  if (s1 || e1) segments.push({ start: s1, end: e1 });
  const s2 = emptyToNull($("start2").value);
  const e2 = emptyToNull($("end2").value);
  if (s2 || e2) segments.push({ start: s2, end: e2 });

  const manual = emptyToNull($("use_manual_deduction").value);
  const recurring = emptyToNull($("is_recurring_group").value);
  const planned = emptyToNull($("planned_hours").value);
  const manualHours = emptyToNull($("manual_deduction_hours").value);

  return {
    subject_ref: emptyToNull($("subject_ref").value),
    date: emptyToNull($("date").value),
    timezone: "Asia/Shanghai",
    segments,
    status: emptyToNull($("status").value),
    notes: emptyToNull($("notes").value),
    planned_hours: planned === null ? null : Number(planned),
    use_manual_deduction: manual === null ? null : manual === "true",
    manual_deduction_hours: manualHours === null ? null : Number(manualHours),
    is_recurring_group: recurring === null ? null : recurring === "true",
    recurring_class_label: emptyToNull($("recurring_class_label").value),
  };
}

function renderVerdict(data) {
  const v = data.verdict || {};
  const citations = (data.citations || [])
    .map((c) => `${c.clause_id} v${c.version}`)
    .join("、") || "（无）";
  const trace = data.trace || {};
  const tools = (trace.tools_called || [])
    .map((t) => `${t.tool}: ${t.reason}`)
    .join(" / ") || "（无）";
  $("verdict").innerHTML = `
    <p><strong>结论：</strong>${v.kind || "未知"}　<strong>有效课消：</strong>${v.hours ?? "—"}</p>
    <p>${v.summary || ""}</p>
    <p>计划课时：${v.planned_hours ?? "—"}　按时长算出：${v.duration_hours ?? "—"}</p>
    <p>引用条款：${citations}</p>
    <details>
      <summary>依据链</summary>
      <p>编号：${trace.trace_id || "—"}</p>
      <p>为何算或为何拒答：${trace.decision_reason || "—"}</p>
      <p>工具：${tools}</p>
      <p>缺字段：${(trace.missing_fields || []).join("、") || "（无）"}</p>
      <p>矛盾：${(trace.conflicts || []).join("、") || "（无）"}</p>
      <p>歧义：${(trace.ambiguities || []).join("、") || "（无）"}</p>
    </details>
  `;
}

$("submit").addEventListener("click", async () => {
  const question = $("question").value.trim();
  const res = await fetch("/api/adjudicate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, case: buildCase(), meta: { client: "web" } }),
  });
  const data = await res.json();
  renderVerdict(data);
});
