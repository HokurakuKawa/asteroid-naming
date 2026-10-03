const PAGE_SIZE = 50;
const state = { all: [], filtered: [], page: 0, selected: null };

const ui = Object.fromEntries([
  "loader", "stats", "query", "reason", "language", "confidence", "evidence", "decision", "year", "sort", "clear",
  "resultTitle", "pageInfo", "prev", "next", "rows", "detail", "distribution",
].map(id => [id, document.getElementById(id)]));

const esc = value => String(value ?? "").replace(/[&<>'"]/g, ch => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
}[ch]));
const fmt = value => new Intl.NumberFormat("zh-CN").format(value);

async function init() {
  try {
    const response = await fetch("./data/catalog.json?v=7");
    if (!response.ok) throw new Error(`静态数据文件返回 ${response.status}`);
    const catalog = await response.json();
    state.all = catalog.items || [];
    for (const item of state.all) {
      item._search = [item.n, item.name, item.p, item.c, item.site, item.disc, item.org, item.origin, item.fr, item.os, item.oe, item.namesake_type, item.zh_name, item.china_relation,
        item.single_review?.namesake, item.single_review?.reason_zh, item.single_review?.decisive_evidence]
        .filter(Boolean).join(" ").toLocaleLowerCase();
    }
    populateFilters();
    renderStats();
    renderDistribution();
    bindEvents();
    applyFilters();
  } catch (error) {
    ui.rows.innerHTML = `<tr><td colspan="4">无法读取静态数据库。请确认 data/catalog.json 已随网站发布。</td></tr>`;
  } finally {
    ui.loader.hidden = true;
  }
}

function valuesFor(key) {
  const counts = new Map();
  for (const item of state.all) {
    const value = item[key];
    if (value) counts.set(value, (counts.get(value) || 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh-CN"));
}

function populateFilters() {
  for (const [value, count] of valuesFor("reason")) {
    ui.reason.insertAdjacentHTML("beforeend", `<option value="${esc(value)}">${esc(value)} (${fmt(count)})</option>`);
  }
  for (const [value, count] of valuesFor("lang")) {
    ui.language.insertAdjacentHTML("beforeend", `<option value="${esc(value)}">${esc(value)} (${fmt(count)})</option>`);
  }
  for (const [value, count] of valuesFor("fs")) {
    ui.confidence.insertAdjacentHTML("beforeend", `<option value="${esc(value)}">${esc(value)} (${fmt(count)})</option>`);
  }
  for (const [value, count] of valuesFor("eg")) {
    ui.evidence.insertAdjacentHTML("beforeend", `<option value="${esc(value)}">${esc(value)} (${fmt(count)})</option>`);
  }
  for (const [value, count] of valuesFor("dm")) {
    ui.decision.insertAdjacentHTML("beforeend", `<option value="${esc(value)}">${esc(value)} (${fmt(count)})</option>`);
  }
}

function renderStats() {
  const citations = state.all.filter(x => x.c).length;
  const years = state.all.map(x => x.dy).filter(Number.isFinite);
  const cards = [
    [fmt(state.all.length), "已命名小行星"],
    [fmt(citations), "有 MPC 命名引文"],
    [years.length ? `${Math.min(...years)}–${Math.max(...years)}` : "—", "发现年份范围"],
  ];
  ui.stats.innerHTML = cards.map(([value, label]) => `<div><strong>${value}</strong><span>${label}</span></div>`).join("");
}

function bindEvents() {
  let timer;
  ui.query.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(applyFilters, 180); });
  [ui.reason, ui.language, ui.confidence, ui.evidence, ui.decision, ui.year, ui.sort].forEach(el => el.addEventListener("change", applyFilters));
  ui.year.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(applyFilters, 180); });
  ui.clear.addEventListener("click", () => {
    ui.query.value = ""; ui.reason.value = ""; ui.language.value = ""; ui.confidence.value = "";
    ui.evidence.value = ""; ui.decision.value = ""; ui.year.value = ""; ui.sort.value = "number";
    applyFilters();
  });
  ui.prev.addEventListener("click", () => { if (state.page > 0) { state.page -= 1; renderRows(); } });
  ui.next.addEventListener("click", () => { if ((state.page + 1) * PAGE_SIZE < state.filtered.length) { state.page += 1; renderRows(); } });
  ui.rows.addEventListener("click", event => {
    const row = event.target.closest("tr[data-index]");
    if (!row) return;
    state.selected = state.filtered[Number(row.dataset.index)];
    renderRows();
    renderDetail(state.selected);
  });
  ui.rows.addEventListener("keydown", event => {
    if (event.key !== "Enter" && event.key !== " ") return;
    const row = event.target.closest("tr[data-index]");
    if (row) row.click();
  });
}

function applyFilters() {
  const query = ui.query.value.trim().toLocaleLowerCase();
  const reason = ui.reason.value;
  const language = ui.language.value;
  const confidence = ui.confidence.value;
  const evidence = ui.evidence.value;
  const decision = ui.decision.value;
  const year = ui.year.value ? Number(ui.year.value) : null;
  state.filtered = state.all.filter(item =>
    (!query || item._search.includes(query)) &&
    (!reason || item.reason === reason) &&
    (!language || item.lang === language) &&
    (!confidence || item.fs === confidence) &&
    (!evidence || item.eg === evidence) &&
    (!decision || item.dm === decision) &&
    (!year || item.dy === year)
  );
  const sorter = {
    number: (a, b) => a.n - b.n,
    name: (a, b) => a.name.localeCompare(b.name, "zh-CN"),
    discovery: (a, b) => String(a.dd || "9999").localeCompare(String(b.dd || "9999")) || a.n - b.n,
  }[ui.sort.value];
  state.filtered.sort(sorter);
  state.page = 0;
  renderRows();
}

function renderRows() {
  const totalPages = Math.max(1, Math.ceil(state.filtered.length / PAGE_SIZE));
  state.page = Math.min(state.page, totalPages - 1);
  const start = state.page * PAGE_SIZE;
  const pageItems = state.filtered.slice(start, start + PAGE_SIZE);
  ui.resultTitle.textContent = `${fmt(state.filtered.length)} 条记录`;
  ui.pageInfo.textContent = `${state.page + 1} / ${totalPages}`;
  ui.prev.disabled = state.page === 0;
  ui.next.disabled = state.page >= totalPages - 1;
  if (!pageItems.length) {
    ui.rows.innerHTML = `<tr><td colspan="4">没有符合条件的记录。</td></tr>`;
    return;
  }
  ui.rows.innerHTML = pageItems.map((item, offset) => {
    const selected = state.selected?.n === item.n ? " class=\"selected\"" : "";
    return `<tr data-index="${start + offset}"${selected} tabindex="0">
      <td><b>(${item.n}) ${esc(item.name)}</b><small>${esc(item.p || "")}</small></td>
      <td>${esc(item.dd || "未知")}<small>${esc(item.site || "")}</small></td>
      <td><span class="tag">${esc(item.reason || "未分类")}</span><small class="status-badge status-${esc(item.fs || "未复核")}">${esc(item.fs || "未复核")}</small></td>
      <td>${esc(item.lang || "—")}</td>
    </tr>`;
  }).join("");
}

function line(label, value) {
  return `<div><dt>${esc(label)}</dt><dd>${esc(value ?? "—")}</dd></div>`;
}

function linkLine(label, value) {
  if (!value) return line(label, null);
  let safe;
  try { const url = new URL(value); if (url.protocol === "http:" || url.protocol === "https:") safe = url.href; } catch (_) {}
  if (!safe) return line(label, value);
  return `<div><dt>${esc(label)}</dt><dd><a href="${esc(safe)}" target="_blank" rel="noopener noreferrer">打开来源</a></dd></div>`;
}

function agentLine(label, agent) {
  if (!agent) return line(label, null);
  return line(label, [agent.category, agent.namesake, agent.type || agent.namesake_type, agent.evidence].filter(Boolean).join(" · "));
}

function singleReview(item) {
  const review = item.single_review;
  if (!review) return "";
  const flags = Array.isArray(review.ambiguity_flags) && review.ambiguity_flags.length
    ? review.ambiguity_flags.join("；") : "无";
  return `<section class="decision-summary single-review"><h3>单次人工式判读</h3><p class="final-reason">${esc(review.reason_zh)}</p><dl>
    ${line("命名对象", review.namesake)}${line("对象类型", review.namesake_type)}
    ${line("判读分类", review.category)}${line("判断可信度", `${review.confidence}/100（Agent 判断分，非统计概率）`)}
    ${line("证据等级", review.evidence_grade)}${line("歧义标志", flags)}
    ${line("决定性证据", review.decisive_evidence)}${linkLine("判读来源", review.source_url)}
  </dl>${alternatives(review)}</section>`;
}

function alternatives(item) {
  if (!Array.isArray(item.alternatives) || !item.alternatives.length) return "";
  return `<ul class="alternatives">${item.alternatives.map(value => `<li><b>${esc(value.category || "备选")}</b>：${esc(value.reason || "")}</li>`).join("")}</ul>`;
}

function supportingSources(item) {
  if (!Array.isArray(item.supporting_sources) || !item.supporting_sources.length) return "";
  const rows = item.supporting_sources.map(source => {
    let link = "";
    try {
      const url = new URL(source.url);
      if (url.protocol === "http:" || url.protocol === "https:") {
        link = ` · <a href="${esc(url.href)}" target="_blank" rel="noopener noreferrer">打开来源</a>`;
      }
    } catch (_) {}
    const level = source.level || source.grade;
    const claim = source.claim ? `：${esc(source.claim)}` : "";
    return `<li><b>${esc(source.label || "辅助来源")}</b>${level ? `（${esc(level)}）` : ""}${claim}${link}</li>`;
  }).join("");
  return `<section><h3>辅助复核来源</h3><ul class="supporting-sources">${rows}</ul></section>`;
}

function renderDetail(item) {
  ui.detail.innerHTML = `
    <div class="detail-heading"><p class="eyebrow">RECORD ${item.n}</p><h2>(${item.n}) ${esc(item.name)}</h2><p>${esc(item.p || "")}</p></div>
    ${singleReview(item)}
    <section class="decision-summary"><h3>${item.single_review ? "最终采用结论" : "专家结论"}</h3><p class="final-reason">${esc(item.fr || item.os || "尚无明确理由。")}</p><dl>
      ${line("最终分类", item.reason)}${line("可信度状态", item.fs)}
      ${line("判断可信度", item.cs == null ? null : `${item.cs}/100（Agent 判断分，非统计概率）`)}${line("证据等级", item.eg)}
      ${line("命名对象", item.origin)}${line("对象类型", item.namesake_type)}
      ${line("子类型", item.subtype)}${line("传统或语言", item.tradition)}
      ${line("中国关联名称", item.zh_name)}${line("中国关联说明", item.china_relation)}
      ${line("复核路径", item.dm)}${line("来源权威性", item.sa)}
    </dl>${alternatives(item)}</section>
    ${supportingSources(item)}
    <section><h3>MPC 命名引文</h3><p class="citation">${esc(item.c || "当前数据中没有命名引文。")}</p></section>
    <section><h3>研究字段</h3><dl>
      ${line("理由分类", item.reason)}${line("分类置信度", item.rc)}
      ${line("名称来源", item.os)}${line("来源判定", item.origin)}
      ${line("来源置信度", item.oc)}${line("复核状态", item.ost)}
      ${line("判定依据", item.oe)}${line("判定方法", item.om)}
      ${line("名称类型", item.lex)}${line("名称来源语言", item.lang || "无法确定")}
      ${line("语言置信度", item.lc)}${line("语言证据", item.le)}
    </dl></section>
    ${item.a1d || item.a2d || item.a3d ? `<details class="audit"><summary>历史复核记录</summary><section><dl>
      ${agentLine("专家 A", item.a1d)}${agentLine("专家 B", item.a2d)}${agentLine("裁决专家 C", item.a3d)}
      ${line("分类信息明确度", item.ce)}${line("审查批次", item.review_batch)}${line("审查时间", item.reviewed_at)}
    </dl></section></details>` : ""}
    ${item.china_a || item.china_b || item.china_c ? `<details class="audit"><summary>中国相关名称复核</summary><section><dl>
      ${agentLine("盲审专家 A", item.china_a)}${agentLine("盲审专家 B", item.china_b)}${agentLine("冲突裁决", item.china_c)}
      ${line("名单匹配状态", item.china_review_status)}${line("网页内容哈希", item.china_source_hash)}
    </dl></section></details>` : ""}
    ${item.r1 || item.r2 ? `<details class="audit"><summary>旧版自动分类记录</summary><section><dl>
      ${line("第一轮分类", item.r1)}${line("第一轮置信度", item.c1)}
      ${line("第一轮依据", item.e1)}${linkLine("第一轮来源", item.s1)}
      ${line("复核分类", item.r2)}${line("复核置信度", item.c2)}
      ${line("复核依据", item.e2)}${linkLine("复核来源", item.s2)}
      ${line("裁决分类", item.r3)}${line("裁决置信度", item.c3)}
      ${line("裁决依据", item.e3)}${line("证据等级", item.el)}
    </dl></section></details>` : ""}
    <section><h3>发现资料</h3><dl>
      ${line("发现日期", item.dd)}${line("发现地点", item.site)}
      ${line("发现者", item.disc)}${line("发现组织", item.org)}
      ${line("发现主体类型", item.actor)}
    </dl></section>
    <section><h3>资料来源</h3><dl>
      ${line("发布参考", item.pr)}${line("名称来源资料", item.ors)}${linkLine("名称来源链接", item.ou)}
      ${line("JPL 查询状态", item.jqs)}${line("JPL SPK-ID", item.jspk)}${line("JPL 命名引文", item.jc)}${line("JPL 引文参考", item.jcr)}${linkLine("JPL 记录", item.ju)}
      ${line("MPC 来源", item.sm)}${line("发现资料来源", item.sd)}
    </dl></section>`;
}

function renderDistribution() {
  const grouped = new Map();
  for (const item of state.all) {
    if (!item.reason || item.reason === "来源未考证") continue;
    const row = grouped.get(item.reason) || {verified: 0, inferred: 0};
    if (["已证实", "高度可信", "较可信"].includes(item.fs)) row.verified += 1; else row.inferred += 1;
    grouped.set(item.reason, row);
  }
  const values = [...grouped.entries()].sort((a, b) => (b[1].verified + b[1].inferred) - (a[1].verified + a[1].inferred));
  const max = Math.max(...values.map(([, value]) => value.verified + value.inferred), 1);
  ui.distribution.innerHTML = `<p class="legend"><span>■ 已证实/较可信</span><span>■ 最佳推断/低置信度</span></p>` + values.map(([value, counts]) => `<div class="bar-row">
    <span>${esc(value)}</span><div><i class="verified" style="width:${(counts.verified / max * 100).toFixed(2)}%"></i><i class="inferred" style="width:${(counts.inferred / max * 100).toFixed(2)}%"></i></div><b>${fmt(counts.verified + counts.inferred)}</b>
  </div>`).join("");
}

init();
