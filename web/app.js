const $ = (id) => document.getElementById(id);

const KIND_LABELS = {
  deduct: "扣课",
  no_deduct: "不扣课",
  not_applicable: "不适用",
  insufficient_evidence: "证据不足",
  ambiguous: "歧义，无法唯一确定",
  not_implemented: "尚未实现",
};

let fixturesCatalog = { baseline_cases: [], extra_examples: [], intent_candidates: [] };
let candidatesState = null;
let currentTimezone = "Asia/Shanghai";

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function emptyToNull(value) {
  if (value === undefined || value === null) return null;
  const text = String(value).trim();
  return text === "" ? null : text;
}

function formatHours(value) {
  if (value === undefined || value === null || value === "") return "—";
  return String(value);
}

function setInput(id, value) {
  const el = $(id);
  if (!el) return;
  if (value === undefined || value === null) {
    el.value = "";
    return;
  }
  if (typeof value === "boolean") {
    el.value = value ? "true" : "false";
    return;
  }
  el.value = String(value);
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
    session_id: emptyToNull($("session_id").value),
    subject_ref: emptyToNull($("subject_ref").value),
    date: emptyToNull($("date").value),
    timezone: currentTimezone || "Asia/Shanghai",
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

function showCandidates(candidates) {
  candidatesState = Array.isArray(candidates) && candidates.length ? candidates : null;
  const panel = $("candidates-panel");
  const view = $("candidates-view");
  if (!candidatesState) {
    panel.hidden = true;
    view.textContent = "";
    return;
  }
  panel.hidden = false;
  view.textContent = JSON.stringify(candidatesState, null, 2);
}

function fillCase(caseData) {
  const data = caseData || {};
  currentTimezone = data.timezone || "Asia/Shanghai";
  setInput("session_id", data.session_id);
  setInput("subject_ref", data.subject_ref);
  setInput("date", data.date);
  const segments = Array.isArray(data.segments) ? data.segments : [];
  setInput("start1", segments[0] ? segments[0].start : null);
  setInput("end1", segments[0] ? segments[0].end : null);
  setInput("start2", segments[1] ? segments[1].start : null);
  setInput("end2", segments[1] ? segments[1].end : null);
  setInput("status", data.status);
  setInput("planned_hours", data.planned_hours);
  if (data.use_manual_deduction === true || data.use_manual_deduction === false) {
    setInput("use_manual_deduction", data.use_manual_deduction);
  } else {
    setInput("use_manual_deduction", null);
  }
  setInput("manual_deduction_hours", data.manual_deduction_hours);
  if (data.is_recurring_group === true || data.is_recurring_group === false) {
    setInput("is_recurring_group", data.is_recurring_group);
  } else {
    $("is_recurring_group").value = "false";
  }
  setInput("recurring_class_label", data.recurring_class_label);
  setInput("notes", data.notes);
}

function findCatalogItem({ id, file }) {
  const lists = [
    ...(fixturesCatalog.baseline_cases || []),
    ...(fixturesCatalog.extra_examples || []),
    ...(fixturesCatalog.intent_candidates || []),
  ];
  if (id) return lists.find((item) => item.id === id) || null;
  if (file) return lists.find((item) => item.file === file) || null;
  return null;
}

async function loadFixturePayload({ id, file }) {
  const cached = findCatalogItem({ id, file });
  if (cached && (cached.case || cached.candidates || cached.question)) {
    return cached;
  }
  const params = new URLSearchParams();
  if (id) params.set("id", id);
  if (file && !id) params.set("file", file);
  const res = await fetch(`/api/fixture?${params.toString()}`);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "载入案例失败");
  }
  return data;
}

async function applyFixture({ id, file, question } = {}) {
  const payload = await loadFixturePayload({ id, file });
  $("question").value = question || payload.question || "";
  fillCase(payload.case);
  showCandidates(payload.candidates);
  if (id) {
    $("fixture").value = `id:${id}`;
  } else if (file) {
    $("fixture").value = `file:${file}`;
  }
  return payload;
}

function toolList(trace) {
  const tools = trace.tools_called || [];
  if (!tools.length) return "<p>工具调用：（无）</p>";
  const items = tools
    .map(
      (entry) =>
        `<li><code>${escapeHtml(entry.tool || "")}</code> — ${escapeHtml(entry.reason || "（无说明）")}</li>`
    )
    .join("");
  const names = tools.map((entry) => entry.tool);
  const calculateNote = names.includes("calculate")
    ? "本案在未拒答后调用了 calculate。"
    : "未拒答才会调用 calculate；本案未调用计算工具。";
  return `
    <p>工具调用顺序（先 refuse，再 retrieve；未拒答才 calculate）：</p>
    <ol class="tools">${items}</ol>
    <p class="note">${calculateNote}</p>
  `;
}

function clauseList(items, emptyLabel) {
  const list = items || [];
  if (!list.length) return `<p>${emptyLabel}：（无）</p>`;
  const lis = list
    .map((item) => `<li><code>${escapeHtml(item.clause_id || "")}</code> v${escapeHtml(item.version ?? "")}</li>`)
    .join("");
  return `<p>${emptyLabel}：</p><ul class="clauses">${lis}</ul>`;
}

function joinList(items) {
  return (items || []).length ? escapeHtml((items || []).join("、")) : "（无）";
}

function formatRoutingStatus(status) {
  const routing = status && status.llm_routing ? status.llm_routing : status || {};
  const el = $("routing-status");
  if (!el) return;
  if (routing.enabled) {
    el.className = "status-pill status-on";
    el.textContent = `LLM 路由：已启用${routing.model ? "（" + routing.model + "）" : ""}`;
  } else if (routing.requested && !routing.has_api_key) {
    el.className = "status-pill status-fallback";
    el.textContent = "LLM 路由：已开开关但无密钥，将回退关键词";
  } else {
    el.className = "status-pill status-off";
    el.textContent = "LLM 路由：未启用（关键词硬定性）";
  }
  const box = $("llm_routing");
  if (box && box.dataset.userTouched !== "true") {
    box.checked = Boolean(routing.requested && routing.has_api_key);
  }
}

function routingBlock(trace) {
  const routing = (trace && trace.routing) || null;
  if (!routing) {
    return `<div class="routing-block"><p>问句路由：本次未记录路由结果。</p></div>`;
  }
  const sourceLabel = { keyword: "关键词硬定性", llm: "LLM 路由", fallback: "失败后回退关键词" }[routing.source] || routing.source;
  const intent = routing.asks_one_on_one_hours ? "判定问句在问一对一课消、计费或扣课" : "未将问句判定为一对一课消/计费意图";
  const impact = routing.affected_decision
    ? "影响：关键词未命中，由 LLM 补上意图后交回编排器（循环课将走不适用）。"
    : routing.source === "fallback"
      ? "影响：路由失败，裁决仍按关键词硬定性，未改写拒答或计算结果。"
      : routing.source === "llm"
        ? "影响：LLM 已参与意图分类，但关键词命中不会被否定；裁决仍由 refuse / retrieve / calculate 给出。"
        : "影响：未启用 LLM，裁决按关键词硬定性进行。";
  const fallback = routing.fallback_reason
    ? `<p>回退原因：${escapeHtml(routing.fallback_reason)}</p>`
    : "";
  return `
    <div class="routing-block">
      <p><strong>问句路由：</strong>${escapeHtml(sourceLabel)}　${escapeHtml(intent)}</p>
      <p>${escapeHtml(routing.summary || "")}</p>
      <p>${escapeHtml(impact)}</p>
      ${fallback}
    </div>
  `;
}

function renderVerdict(data, { expandTrace = false } = {}) {
  if (data && data.error && !data.verdict) {
    $("verdict").innerHTML = `<p class="fail">${escapeHtml(data.error)}</p>`;
    return;
  }
  const v = data.verdict || {};
  const kind = v.kind || "未知";
  const kindLabel = KIND_LABELS[kind] || kind;
  const citations = data.citations || [];
  const trace = data.trace || {};
  const anomaly = trace.anomaly;
  const anomalyBlock =
    anomaly == null || anomaly === ""
      ? "<p>异常标记：<span class=\"note\">（无）</span></p>"
      : `<p class="anomaly-flag">异常标记：<code>${escapeHtml(anomaly)}</code></p>`;
  $("verdict").innerHTML = `
    <p><strong>结论：</strong><span class="kind kind-${escapeHtml(kind)}">${escapeHtml(kindLabel)}</span>
      <code>${escapeHtml(kind)}</code>
     　<strong>有效课消：</strong>${escapeHtml(formatHours(v.hours))}</p>
    <p>${escapeHtml(v.summary || "")}</p>
    <p>计划课时：${escapeHtml(formatHours(v.planned_hours))}　按时长算出：${escapeHtml(formatHours(v.duration_hours))}</p>
    ${clauseList(citations, "引用条款")}
    <details id="trace-panel" ${expandTrace ? "open" : ""}>
      <summary>展开完整依据链 / 决策轨迹</summary>
      <p>轨迹编号：<code>${escapeHtml(trace.trace_id || "—")}</code></p>
      ${routingBlock(trace)}
      <p>为何算或为何拒答：${escapeHtml(trace.decision_reason || "—")}</p>
      ${toolList(trace)}
      ${clauseList(trace.clauses_used, "依据链引用条款")}
      ${anomalyBlock}
      <p>缺字段：${joinList(trace.missing_fields)}</p>
      <p>矛盾：${joinList(trace.conflicts)}</p>
      <p>歧义：${joinList(trace.ambiguities)}</p>
    </details>
  `;
}

async function submitAdjudicate({ expandTrace = false } = {}) {
  const question = $("question").value.trim();
  const payload = {
    question,
    case: buildCase(),
    meta: { client: "web", llm_routing: Boolean($("llm_routing") && $("llm_routing").checked) },
  };
  if (candidatesState) payload.candidates = candidatesState;
  const res = await fetch("/api/adjudicate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  renderVerdict(data, { expandTrace });
  return data;
}

function addOptions(select, label, items, valuePrefix) {
  if (!items || !items.length) return;
  const group = document.createElement("optgroup");
  group.label = label;
  items.forEach((item) => {
    const option = document.createElement("option");
    const key = valuePrefix === "id" ? item.id : item.file;
    option.value = `${valuePrefix}:${key}`;
    option.textContent = item.id ? `${item.id}　${item.title}` : item.file;
    group.appendChild(option);
  });
  select.appendChild(group);
}

async function init() {
  $("submit").addEventListener("click", () => {
    submitAdjudicate({ expandTrace: true }).catch((error) => {
      $("verdict").innerHTML = `<p class="fail">${escapeHtml(error.message || error)}</p>`;
    });
  });
  if ($("llm_routing")) {
    $("llm_routing").addEventListener("change", () => {
      $("llm_routing").dataset.userTouched = "true";
    });
  }
  $("fixture").addEventListener("change", async (event) => {
    const value = event.target.value;
    if (!value) {
      showCandidates(null);
      return;
    }
    const [kind, ...rest] = value.split(":");
    const ref = rest.join(":");
    try {
      await applyFixture(kind === "id" ? { id: ref } : { file: ref });
    } catch (error) {
      $("verdict").innerHTML = `<p class="fail">${escapeHtml(error.message || error)}</p>`;
    }
  });

  try {
    const res = await fetch("/api/fixtures");
    fixturesCatalog = await res.json();
    addOptions($("fixture"), "冻结基线 18 题", fixturesCatalog.baseline_cases || [], "id");
    addOptions($("fixture"), "循环课问句候选集（未冻结）", fixturesCatalog.intent_candidates || [], "id");
    addOptions($("fixture"), "其他合成案例（未收入冻结基线）", fixturesCatalog.extra_examples || [], "file");
  } catch (error) {
    $("verdict").innerHTML = `<p class="fail">无法载入合成案例目录：${escapeHtml(error.message || error)}</p>`;
  }

  try {
    const statusRes = await fetch("/api/status");
    if (statusRes.ok) formatRoutingStatus(await statusRes.json());
  } catch (error) {
    const el = $("routing-status");
    if (el) {
      el.className = "status-pill status-fallback";
      el.textContent = "LLM 路由：无法读取状态";
    }
  }

  const params = new URLSearchParams(window.location.search);
  const caseId = emptyToNull(params.get("case"));
  const file = emptyToNull(params.get("file"));
  if (!caseId && !file) return;
  try {
    await applyFixture({ id: caseId, file });
    await submitAdjudicate({ expandTrace: true });
  } catch (error) {
    $("verdict").innerHTML = `<p class="fail">${escapeHtml(error.message || error)}</p>`;
  }
}

init();
