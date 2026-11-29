const KIND_LABELS = {
  deduct: "扣课",
  no_deduct: "不扣课",
  not_applicable: "不适用",
  insufficient_evidence: "证据不足",
  ambiguous: "歧义",
  not_implemented: "尚未实现",
};

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatHours(value) {
  if (value === undefined || value === null || value === "") return "—";
  return String(value);
}

function formatKind(kind) {
  if (!kind) return "—";
  return `${KIND_LABELS[kind] || kind}（${kind}）`;
}

function formatStamp(iso) {
  if (!iso) return "尚无跑分时间";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return `${iso}（Asia/Shanghai）`;
  const parts = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
  return `${parts}（Asia/Shanghai）`;
}

function compactVerdict(kind, hours, anomaly) {
  const parts = [formatKind(kind), `课时 ${formatHours(hours)}`];
  if (anomaly) parts.push(`异常 ${anomaly}`);
  return parts.join(" · ");
}

function resultBadge(passed) {
  if (passed === true) return '<span class="badge badge-pass">通过</span>';
  if (passed === false) return '<span class="badge badge-fail">失败</span>';
  return '<span class="badge badge-pending">尚未跑分</span>';
}

function renderRow(item) {
  const expect = item.expect || {};
  const actual = item.actual;
  const expectText = compactVerdict(expect.verdict_kind, expect.hours, expect.anomaly);
  const actualText = actual
    ? compactVerdict(actual.kind, actual.hours, actual.anomaly)
    : "尚未跑分";
  const errors = (item.errors || []).map((error) => `<li>${escapeHtml(error)}</li>`).join("");
  const errorBlock = item.passed === false
    ? `<div class="fail-reasons"><p>失败原因：</p><ul>${errors || "<li>（未提供）</li>"}</ul></div>`
    : "";
  const href = item.adjudicate_href || `/?case=${encodeURIComponent(item.id)}`;
  const question = item.question || "";
  return `
    <tr class="${item.passed === false ? "row-fail" : item.passed === true ? "row-pass" : "row-pending"}">
      <td><code>${escapeHtml(item.id)}</code></td>
      <td>
        <div>${escapeHtml(item.title || item.id)}</div>
        <div class="question-preview">${escapeHtml(question)}</div>
      </td>
      <td>${escapeHtml(expectText)}</td>
      <td>${escapeHtml(actualText)}</td>
      <td>${resultBadge(item.passed)}</td>
      <td><a href="${escapeHtml(href)}">查看裁决与依据链</a></td>
    </tr>
    <tr class="row-detail">
      <td colspan="6">
        <details>
          <summary>对照细节</summary>
          <p>期望：${escapeHtml(expect.summary || "—")}</p>
          <p>期望 kind / 课时 / 计划 / 时长 / 异常：
            ${escapeHtml(formatKind(expect.verdict_kind))} /
            ${escapeHtml(formatHours(expect.hours))} /
            ${escapeHtml(formatHours(expect.planned_hours))} /
            ${escapeHtml(formatHours(expect.duration_hours))} /
            ${escapeHtml(expect.anomaly ?? "（无）")}</p>
          <p>实际 kind / 课时 / 计划 / 时长 / 异常：
            ${escapeHtml(actual ? formatKind(actual.kind) : "—")} /
            ${escapeHtml(actual ? formatHours(actual.hours) : "—")} /
            ${escapeHtml(actual ? formatHours(actual.planned_hours) : "—")} /
            ${escapeHtml(actual ? formatHours(actual.duration_hours) : "—")} /
            ${escapeHtml(actual && actual.anomaly != null ? actual.anomaly : "（无）")}</p>
          ${errorBlock}
        </details>
      </td>
    </tr>
  `;
}

function render(data, { notice } = {}) {
  const policy = data.baseline_policy || {};
  $("policy").textContent =
    `引擎状态：${data.engine_status || "未知"}。基线只读：${policy.official_baseline_readonly}。开心路径只做冒烟：${policy.happy_path_is_smoke_only}。正式基线：${policy.official_baseline || "eval/baseline/cases.json"}。`;

  const scored = data.engine_status === "scored";
  const counts = scored
    ? `合计 ${data.passed}/${data.case_count} 通过，失败 ${data.failed}。`
    : `已列出冻结 ${data.case_count} 题，但还没有候选跑分结果。请点「按现行口径重新跑分」。`;
  $("counts").innerHTML = `<strong>${escapeHtml(counts)}</strong>`;
  if (data.failed_ids && data.failed_ids.length) {
    $("counts").innerHTML += ` 失败题号：${escapeHtml(data.failed_ids.join("、"))}`;
  }

  const metaBits = [
    `结果文件：${data.results_path || "eval/candidate/results/e2e-scores.json"}（只写候选目录）`,
    `跑分时间：${formatStamp(data.scored_at)}`,
  ];
  if (notice) metaBits.unshift(notice);
  if (data.scores_error) metaBits.push(`读取失败：${data.scores_error}`);
  $("score-meta").textContent = metaBits.join(" ");

  const root = $("groups");
  root.innerHTML = "";
  (data.groups || []).forEach((group) => {
    const wrap = document.createElement("section");
    wrap.className = "eval-group";
    const groupScore = `${group.passed}/${group.case_count} 通过`;
    const pending = group.pending ? `，尚未跑分 ${group.pending}` : "";
    const failed = group.failed ? `，失败 ${group.failed}` : "";
    wrap.innerHTML = `
      <h2>${escapeHtml(group.title)} <small>(${escapeHtml(group.type)} / ${escapeHtml(group.role)} · ${escapeHtml(groupScore)}${escapeHtml(failed)}${escapeHtml(pending)})</small></h2>
      ${group.must_catch ? `<p class="note">${escapeHtml(group.must_catch)}</p>` : ""}
      <table>
        <thead>
          <tr>
            <th>题号</th>
            <th>题目 / 问句要点</th>
            <th>期望</th>
            <th>实际</th>
            <th>结果</th>
            <th>依据链</th>
          </tr>
        </thead>
        <tbody>${(group.results || []).map(renderRow).join("") || '<tr><td colspan="6">本组没有冻结题</td></tr>'}</tbody>
      </table>
    `;
    root.appendChild(wrap);
  });
}

function $(id) {
  return document.getElementById(id);
}

async function fetchSummary() {
  const res = await fetch("/api/eval/summary");
  if (!res.ok) throw new Error("读取评测汇总失败");
  return res.json();
}

async function rescore() {
  const button = $("rescore");
  button.disabled = true;
  button.textContent = "正在跑分…";
  try {
    const res = await fetch("/api/eval/score", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "跑分失败");
    render(data, { notice: "已按现行口径重新跑分，结果已写入候选目录，基线未被改写。" });
  } catch (error) {
    $("counts").innerHTML = `<span class="fail">${escapeHtml(error.message || error)}</span>`;
  } finally {
    button.disabled = false;
    button.textContent = "按现行口径重新跑分";
  }
}

async function init() {
  $("rescore").addEventListener("click", () => {
    rescore();
  });
  try {
    const data = await fetchSummary();
    render(data);
    if (data.engine_status !== "scored") {
      await rescore();
    }
  } catch (error) {
    $("counts").innerHTML = `<span class="fail">${escapeHtml(error.message || error)}</span>`;
  }
}

init();
