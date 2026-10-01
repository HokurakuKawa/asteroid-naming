const PAGE_SIZE = 50;
const state = { all: [], filtered: [], page: 0, selected: null };

const ui = Object.fromEntries([
  "status", "stats", "query", "reason", "language", "year", "sort", "clear",
  "resultTitle", "pageInfo", "prev", "next", "rows", "detail", "distribution",
].map(id => [id, document.getElementById(id)]));

const esc = value => String(value ?? "").replace(/[&<>'"]/g, ch => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;",
}[ch]));
const fmt = value => new Intl.NumberFormat("zh-CN").format(value);

async function init() {
  try {
    const response = await fetch("./data/catalog.json");
    if (!response.ok) throw new Error(`静态数据文件返回 ${response.status}`);
    const catalog = await response.json();
    state.all = catalog.items || [];
    for (const item of state.all) {
      item._search = [item.n, item.name, item.p, item.c, item.site, item.disc, item.org]
        .filter(Boolean).join(" ").toLocaleLowerCase();
    }
    populateFilters();
    renderStats(catalog.generated_at);
    renderDistribution();
    bindEvents();
    applyFilters();
    ui.status.textContent = `静态数据库已就绪 · ${fmt(state.all.length)} 条记录`;
  } catch (error) {
    ui.status.textContent = `载入失败：${error.message}`;
    ui.rows.innerHTML = `<tr><td colspan="4">无法读取静态数据库。请确认 data/catalog.json 已随网站发布。</td></tr>`;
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
}

function renderStats(generatedAt) {
  const citations = state.all.filter(x => x.c).length;
  const discoveries = state.all.filter(x => x.dd).length;
  const years = state.all.map(x => x.dy).filter(Number.isFinite);
  const lexical = state.all.filter(x => x.lang && x.lex === "词汇性名称").length;
  const cards = [
    [fmt(state.all.length), "已命名小行星"],
    [fmt(citations), "有 MPC 命名引文"],
    [fmt(discoveries), "有发现资料"],
    [fmt(lexical), "高置信度词汇语言"],
    [years.length ? `${Math.min(...years)}–${Math.max(...years)}` : "—", "发现年份范围"],
  ];
  ui.stats.innerHTML = cards.map(([value, label]) => `<div><strong>${value}</strong><span>${label}</span></div>`).join("");
  if (generatedAt) ui.status.title = `静态数据生成时间：${generatedAt}`;
}

function bindEvents() {
  let timer;
  ui.query.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(applyFilters, 180); });
  [ui.reason, ui.language, ui.year, ui.sort].forEach(el => el.addEventListener("change", applyFilters));
  ui.year.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(applyFilters, 180); });
  ui.clear.addEventListener("click", () => {
    ui.query.value = ""; ui.reason.value = ""; ui.language.value = ""; ui.year.value = ""; ui.sort.value = "number";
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
  const year = ui.year.value ? Number(ui.year.value) : null;
  state.filtered = state.all.filter(item =>
    (!query || item._search.includes(query)) &&
    (!reason || item.reason === reason) &&
    (!language || item.lang === language) &&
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
      <td><span class="tag">${esc(item.reason || "未知")}</span></td>
      <td>${esc(item.lang || "—")}</td>
    </tr>`;
  }).join("");
}

function line(label, value) {
  return `<div><dt>${esc(label)}</dt><dd>${esc(value ?? "—")}</dd></div>`;
}

function renderDetail(item) {
  ui.detail.innerHTML = `
    <div class="detail-heading"><p class="eyebrow">RECORD ${item.n}</p><h2>(${item.n}) ${esc(item.name)}</h2><p>${esc(item.p || "")}</p></div>
    <section><h3>MPC 命名引文</h3><p class="citation">${esc(item.c || "当前数据中没有命名引文。")}</p></section>
    <section><h3>研究字段</h3><dl>
      ${line("理由分类", item.reason)}${line("分类置信度", item.rc)}
      ${line("名称词汇状态", item.lex)}${line("词汇语言", item.lang || "不判定")}
      ${line("语言置信度", item.lc)}${line("语言证据", item.le)}
    </dl></section>
    <section><h3>发现资料</h3><dl>
      ${line("发现日期", item.dd)}${line("发现地点", item.site)}
      ${line("发现者", item.disc)}${line("发现组织", item.org)}
      ${line("发现主体类型", item.actor)}
    </dl></section>
    <section><h3>资料来源</h3><dl>
      ${line("发布参考", item.pr)}${line("MPC 来源", item.sm)}${line("发现资料来源", item.sd)}
    </dl></section>`;
}

function renderDistribution() {
  const values = valuesFor("reason");
  const max = Math.max(...values.map(([, count]) => count), 1);
  ui.distribution.innerHTML = values.map(([value, count]) => `<div class="bar-row">
    <span>${esc(value)}</span><div><i style="width:${(count / max * 100).toFixed(2)}%"></i></div><b>${fmt(count)}</b>
  </div>`).join("");
}

init();
