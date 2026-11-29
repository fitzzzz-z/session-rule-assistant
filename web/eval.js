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
  if (data.llm_routing) formatRoutingStatus({ llm_routing: data.llm_routing });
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

function formatRoutingStatus(status) {
  const routing = (status && status.llm_routing) || status || {};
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
}

function renderIntent(data, { notice } = {}) {
  const policy = $("intent-policy");
  if (policy && data.description) policy.textContent = data.description;
  const scored = data.engine_status === "scored";
  const counts = scored
    ? `候选集 ${data.passed}/${data.case_count} 通过，失败 ${data.failed || 0}。模式：${data.mode || "未知"}。`
    : `已列出 ${data.case_count} 道未冻结问法，尚未跑分。关键词路径下部分改写题预计失败，这正是路由层要补的。`;
  $("intent-counts").innerHTML = `<strong>${escapeHtml(counts)}</strong>`;
  if (data.failed_ids && data.failed_ids.length) {
    $("intent-counts").innerHTML += ` 失败题号：${escapeHtml(data.failed_ids.join("、"))}`;
  }
  const metaBits = [
    `结果文件：${data.results_path || "eval/candidate/results/intent-scores.json"}（只写候选目录）`,
    `跑分时间：${formatStamp(data.scored_at)}`,
  ];
  if (notice) metaBits.unshift(notice);
  if (data.scores_error) metaBits.push(`读取失败：${data.scores_error}`);
  $("intent-meta").textContent = metaBits.join(" ");

  const rows = (data.results || [])
    .map((item) => {
      const expectKind = formatKind((item.expect || {}).verdict_kind);
      const actualKind = item.actual ? formatKind(item.actual.kind) : "尚未跑分";
      const keyword = item.keyword_expected_hit ? "关键词可命中" : "关键词可能漏判";
      const routingSummary = item.actual && item.actual.routing ? item.actual.routing.summary || item.actual.routing.source : "";
      const errors = (item.errors || []).map((error) => `<li>${escapeHtml(error)}</li>`).join("");
      const errorBlock = item.passed === false
        ? `<div class="fail-reasons"><p>失败原因：</p><ul>${errors || "<li>（未提供）</li>"}</ul></div>`
        : "";
      const href = item.adjudicate_href || `/?case=${encodeURIComponent(item.id)}`;
      return `
        <tr class="${item.passed === false ? "row-fail" : item.passed === true ? "row-pass" : "row-pending"}">
          <td><code>${escapeHtml(item.id)}</code></td>
          <td>
            <div>${escapeHtml(item.title || item.id)}</div>
            <div class="question-preview">${escapeHtml(item.question || "")}</div>
            <div class="question-preview">${escapeHtml(keyword)}${item.notes ? " · " + item.notes : ""}</div>
          </td>
          <td>${escapeHtml(expectKind)}</td>
          <td>${escapeHtml(actualKind)}${routingSummary ? `<div class="question-preview">${escapeHtml(routingSummary)}</div>` : ""}</td>
          <td>${resultBadge(item.passed)}</td>
          <td><a href="${escapeHtml(href)}">查看裁决与依据链</a></td>
        </tr>
        <tr class="row-detail">
          <td colspan="6">
            <details>
              <summary>对照细节</summary>
              ${errorBlock || "<p>路由与结论见上表；裁决仍由 refuse / retrieve / calculate 给出。</p>"}
            </details>
          </td>
        </tr>
      `;
    })
    .join("");
  $("intent-results").innerHTML = `
    <table>
      <thead>
        <tr>
          <th>题号</th>
          <th>问法</th>
          <th>期望</th>
          <th>实际</th>
          <th>结果</th>
          <th>依据链</th>
        </tr>
      </thead>
      <tbody>${rows || '<tr><td colspan="6">没有候选问法</td></tr>'}</tbody>
    </table>
  `;
}

async function fetchSummary() {
  const res = await fetch("/api/eval/summary");
  if (!res.ok) throw new Error("读取评测汇总失败");
  return res.json();
}

async function fetchIntent() {
  const res = await fetch("/api/eval/intent");
  if (!res.ok) throw new Error("读取候选问法失败");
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

async function rescoreIntent(mode) {
  const keywordBtn = $("rescore-intent-keyword");
  const mockBtn = $("rescore-intent-mock");
  const buttons = [keywordBtn, mockBtn];
  buttons.forEach((button) => {
    if (!button) return;
    button.disabled = true;
  });
  if (mode === "mock-llm" && mockBtn) mockBtn.textContent = "正在跑分…";
  if (mode === "keyword" && keywordBtn) keywordBtn.textContent = "正在跑分…";
  try {
    const res = await fetch("/api/eval/score-intent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || "候选跑分失败");
    const notice = mode === "mock-llm"
      ? "已用确定性 mock LLM 跑完候选集，结果只写入候选目录。"
      : "已按关键词硬定性跑完候选集；部分改写题失败是预期现象。";
    renderIntent(data, { notice });
  } catch (error) {
    $("intent-counts").innerHTML = `<span class="fail">${escapeHtml(error.message || error)}</span>`;
  } finally {
    if (keywordBtn) {
      keywordBtn.disabled = false;
      keywordBtn.textContent = "按关键词跑候选集";
    }
    if (mockBtn) {
      mockBtn.disabled = false;
      mockBtn.textContent = "按 mock LLM 跑候选集";
    }
  }
}

async function init() {
  $("rescore").addEventListener("click", () => {
    rescore();
  });
  $("rescore-intent-keyword").addEventListener("click", () => {
    rescoreIntent("keyword");
  });
  $("rescore-intent-mock").addEventListener("click", () => {
    rescoreIntent("mock-llm");
  });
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
  try {
    const data = await fetchSummary();
    render(data);
    if (data.engine_status !== "scored") {
      await rescore();
    }
  } catch (error) {
    $("counts").innerHTML = `<span class="fail">${escapeHtml(error.message || error)}</span>`;
  }
  try {
    const intent = await fetchIntent();
    renderIntent(intent);
  } catch (error) {
    $("intent-counts").innerHTML = `<span class="fail">${escapeHtml(error.message || error)}</span>`;
  }
}

init();
