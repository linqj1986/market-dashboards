// 宏观水温 · 页面逻辑：读取 data.json 渲染，权重可调并实时重算总分。
const $ = (id) => document.getElementById(id);
const STORE_KEY = 'macro-water-temp:weights';

let data = null;
const groups = new Map();   // id -> group
let weights = {};           // id -> 原始权重（滑块值）
const sliders = new Map();  // id -> <input type=range>

const ZONES = [
  { id: 'ice',  max: 25 },
  { id: 'cold', max: 50 },
  { id: 'warm', max: 75 },
  { id: 'boil', max: Infinity },
];

function zoneOf(score) {
  if (score == null) return { id: 'unknown', status: '暂无' };
  const z = ZONES.find((z) => score < z.max) || ZONES.at(-1);
  const status = { ice: '冰水期', cold: '偏冷期', warm: '温水期', boil: '沸水期' }[z.id];
  return { ...z, status };
}

function mean(xs) {
  const v = xs.filter((x) => x != null);
  return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
}

function groupScore(g) {
  return g._score ?? mean(g.items.map((i) => i.score));
}

function effectiveWeights(raw) {
  const total = Object.values(raw).reduce((a, b) => a + Math.max(0, b), 0);
  const out = {};
  for (const k of Object.keys(raw)) out[k] = total ? (Math.max(0, raw[k]) / total) * 100 : 0;
  return out;
}

function totalScore() {
  const keys = [...groups.keys()].filter((k) => groupScore(groups.get(k)) != null && weights[k] > 0);
  if (!keys.length) return null;
  const eff = effectiveWeights(Object.fromEntries(keys.map((k) => [k, weights[k]])));
  return keys.reduce((a, k) => a + groupScore(groups.get(k)) * eff[k], 0) / 100;
}

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

function loadWeights(defaults) {
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {}; } catch { saved = {}; }
  weights = {};
  for (const [id, def] of Object.entries(defaults)) {
    const v = Number(saved[id]);
    weights[id] = Number.isFinite(v) && v >= 0 && v <= 100 ? v : def;
  }
}

function saveWeights() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(weights)); } catch { /* 隐私模式忽略 */ }
}

function syncSlider(input) {
  input.style.setProperty('--p', `${((input.value - input.min) / (input.max - input.min)) * 100}%`);
}

function buildItem(it) {
  const row = el('div', 'item');
  row.dataset.status = it.status;
  const main = el('div', 'item-main');
  main.append(el('div', 'item-name', it.name));
  const src = (it.source || '').replace(/（[^）]*）/g, '');
  const note = it.status === 'unavailable' ? it.note : `${it.note} · ${src}`;
  const noteEl = el('div', 'item-note', note);
  noteEl.title = it.source || '';
  main.append(noteEl);
  row.append(main, el('div', 'item-value', it.display), el('div', 'item-score', it.score == null ? '—' : `${it.score.toFixed(1)} 分`));
  return row;
}

function buildGroup(g) {
  groups.set(g.id, g);
  const card = el('article', 'card');
  card.dataset.group = g.id;
  const head = el('header', 'card-head');
  head.append(el('h3', null, g.title), el('span', 'card-score'));
  card.append(head);
  for (const it of g.items) card.append(buildItem(it));

  const row = el('div', 'weight-row');
  const label = el('label', null, '配置权重');
  label.htmlFor = `w-${g.id}`;
  const input = el('input');
  input.type = 'range';
  input.id = `w-${g.id}`;
  input.min = '0'; input.max = '100'; input.step = '1';
  input.value = String(weights[g.id]);
  input.setAttribute('aria-label', `${g.title} 配置权重`);
  syncSlider(input);
  input.addEventListener('input', () => {
    weights[g.id] = Number(input.value);
    syncSlider(input);
    saveWeights();
    update();
  });
  sliders.set(g.id, input);
  const text = el('span', 'weight-text');
  row.append(label, input, text);
  card.append(row);
  return card;
}

function buildColumn(col) {
  const wrap = el('div', 'col');
  for (const sec of col.sections) {
    const s = el('section', 'col-section');
    if (sec.title) s.append(el('h3', 'sec-label', sec.title));
    for (const g of sec.groups) s.append(buildGroup(g));
    wrap.append(s);
  }
  return wrap;
}

function update() {
  const total = totalScore();
  const zone = zoneOf(total);
  $('score').textContent = total == null ? '--' : total.toFixed(2);
  const status = $('status');
  status.textContent = zone.status;
  status.dataset.zone = zone.id;
  const marker = $('marker');
  if (total == null) { marker.hidden = true; } else {
    marker.hidden = false;
    marker.style.insetInlineStart = `${Math.min(100, Math.max(0, total))}%`;
  }
  for (const lab of $('gauge-labels').children) {
    lab.dataset.active = String(lab.dataset.zone === zone.id);
  }

  const eff = effectiveWeights(weights);
  for (const [id, g] of groups) {
    const card = document.querySelector(`.card[data-group="${id}"]`);
    if (!card) continue;
    const sc = groupScore(g);
    card.querySelector('.card-score').textContent = sc == null ? '暂无评分' : `${sc.toFixed(1)} 分`;
    const txt = card.querySelector('.weight-text');
    txt.replaceChildren(
      document.createTextNode(`${weights[id]} 生效 `),
      el('b', null, `${eff[id].toFixed(1)}%`),
    );
  }
}

function renderFoot() {
  const foot = $('foot');
  foot.replaceChildren();
  const st = data.items_status || {};
  const bad = Object.entries(st).filter(([, v]) => v.status !== 'ok');
  if (bad.length) {
    const p = el('p', 'warn', `数据源异常：${bad.map(([k, v]) => `${v.source}（${v.status === 'stale' ? '数据过期' : v.reason || '不可用'}）`).join('；')}`);
    p.append(document.createTextNode('。本机网络受限时可设置 HTTPS_PROXY 后重跑 fetch_data.py。'));
    foot.append(p);
  }
  foot.append(el('p', null,
    `评分：各指标在历史窗口内取百分位（方向按冷热调整），因子分 = 70% 水平分 + 30% 90 日动量分；因子组分 = 组内指标均值；总分 = 有效权重加权。`));
}

async function load() {
  let res;
  try {
    res = await fetch('data.json', { cache: 'no-store' });
  } catch (e) {
    showError('无法读取 data.json。请通过本地 HTTP 服务打开（例如 python -m http.server），不要直接双击 index.html。');
    return;
  }
  if (!res.ok) { showError(`读取 data.json 失败：HTTP ${res.status}`); return; }
  data = await res.json();

  const asOf = data.as_of ?? '—';
  const gen = (data.generated_at ?? '').slice(0, 16).replace('T', ' ');
  $('subtitle').textContent = `观测截止 ${asOf} UTC · 数据生成 ${gen} UTC`;
  $('lw').textContent = Math.round((data.level_weight ?? 0.7) * 100);
  $('mw').textContent = Math.round((1 - (data.level_weight ?? 0.7)) * 100);
  $('md').textContent = data.momentum_days ?? 90;

  const defaults = {};
  for (const col of data.columns) for (const sec of col.sections) for (const g of sec.groups) defaults[g.id] = g.weight_default;
  loadWeights(defaults);

  const cols = $('columns');
  cols.replaceChildren(...data.columns.map(buildColumn));
  renderFoot();
  update();
}

function showError(msg) {
  const box = el('div', 'error-box', msg);
  document.querySelector('.container').append(box);
  $('subtitle').textContent = '加载失败';
}

$('reset-weights').addEventListener('click', () => {
  for (const [id, g] of groups) weights[id] = g.weight_default;
  for (const [id, input] of sliders) { input.value = String(weights[id]); syncSlider(input); }
  saveWeights();
  update();
});

load();
