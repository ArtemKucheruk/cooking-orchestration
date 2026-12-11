// Web chat: asks the real agent (POST /api/ask, server-sent events) and draws what filled its context.
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = n => Math.round(n).toLocaleString('en-US');
const secs = ms => (ms / 1000).toFixed(2) + ' s';

let INFO = null;            // /api/info: parts, cap, examples, example jar, pantry, model
let turns = [];             // {q, steps, answer, result, parts, error, open}
let shown = -1;             // which turn the jar shows (-1 = the example)
let peekKey = null;         // which part's real text is open under the legend
let busy = false;

const SHORT = { system: 'system', history: 'history', chunks: 'chunks', tool: 'tool', question: 'question', answer: 'output' };
const STEP_NAMES = { rewrite: 'follow-up', router: 'router', pantry: 'pantry', retrieve: 'recipe search', check: 'allergen check', tool: 'MCP tool', answer: 'answer' };

// ---------- the jar ----------
function total(parts) { return Object.values(parts).reduce((a, b) => a + b, 0); }
function pctOf(parts) { return Math.round(total(parts) / INFO.cap * 100); }

function drawJar() {
  const liq = $('#liq'), turn = turns[shown];
  const parts = turn ? turn.parts : (shown === -1 && !turns.length ? INFO.example_jar.parts : null);
  document.querySelectorAll('.filling').forEach(e => e.remove());
  liq.innerHTML = '';
  liq.classList.toggle('peeking', !!(turn && turn.parts && peekKey));
  if (turn && !turn.result && !turn.error) {  // still answering: a moving hatch, no numbers yet
    const f = document.createElement('div'); f.className = 'filling'; $('#jar').appendChild(f);
  }
  if (parts) {
    // thin layers get a 6px minimum; the biggest layer gives that room back so the fill stays true to the %
    const min = 6, keys = INFO.parts.map(p => p.key), vals = keys.map(k => parts[k] || 0);
    const big = vals.indexOf(Math.max(...vals));
    const pc = v => v / INFO.cap * 100;
    const giveBack = vals.map((v, i) => v && i !== big ? `max(0px, ${min}px - ${pc(v)}%)` : '').filter(Boolean).join(' - ');
    INFO.parts.forEach((p, i) => {
      if (!vals[i]) return;
      const d = document.createElement('div');
      d.className = 'ly' + (peekKey === p.key ? ' hi' : '');
      d.style.flexBasis = i === big && giveBack ? `calc(${pc(vals[i])}% - ${giveBack})` : `${pc(vals[i])}%`;
      d.style[matchMedia('(max-width: 860px)').matches ? 'minWidth' : 'minHeight'] = min + 'px';
      d.style.background = p.color;
      d.title = `${p.label}: ${fmt(vals[i])} tokens`;
      liq.appendChild(d);
    });
  }
  // tide mark: the answer before the one shown
  const prev = prevDone(shown), tide = $('#tide');
  if (turn && turn.parts && prev) {
    const p = Math.min(100, pctOf(prev.parts));
    tide.hidden = false;
    tide.style.bottom = matchMedia('(max-width: 860px)').matches ? '' : `calc(10px + (100% - 20px) * ${p / 100})`;
    tide.style.left = matchMedia('(max-width: 860px)').matches ? `calc(6px + (100% - 12px) * ${p / 100})` : '';
  } else tide.hidden = true;
  drawStats(parts, turn, prev);
}

function prevDone(i) {
  for (let j = i - 1; j >= 0; j--) if (turns[j].parts) return turns[j];
  return null;
}

function drawStats(parts, turn, prev) {
  const example = !turn;
  $('#tag').hidden = !example;
  $('#tag').textContent = 'example: one recorded answer';
  $('#pct').textContent = parts ? pctOf(parts) : turn?.result || turn?.error ? '–' : '…';
  $('#delta').hidden = !(turn && parts && prev);
  if (prev) $('#delta').textContent = `previous answer: ${pctOf(prev.parts)}%`;
  const tel = turn?.result?.telemetry;
  $('#sub').innerHTML = example ? 'a recipe question with one tool,<br>recorded on 10 Dec'
    : parts ? `this answer: ${fmt(total(parts))} tokens<br>${fmt(tel.prompt_tokens)} in · ${fmt(tel.completion_tokens)} out`
    : turn?.error ? 'no answer: see the chat' : turn?.result ? 'no token numbers for this answer' : 'answering…';
  $('#leg').innerHTML = INFO.parts.map(p => {
    const v = parts ? parts[p.key] || 0 : null;
    const val = v === null ? '' : (p.key === 'answer' ? fmt(v) : '≈ ' + fmt(v));
    const label = p.key === 'history' ? (v ? 'earlier messages' : 'earlier chat: not sent') : p.key === 'answer' ? 'model output' : p.label;
    return `<button data-k="${p.key}" class="${peekKey === p.key ? 'on' : ''}" ${turn && parts ? '' : 'disabled'}><i style="background:${p.color}"></i>${esc(label)}<em>${val}</em></button>`;
  }).join('') + (turn && parts && peekKey ? `<div class="peek">${esc(turn.result.peek?.[peekKey] || '')}</div>` : '');
  if (parts) {
    const share = Math.round((parts.system || 0) / total(parts) * 100);
    $('#fact').innerHTML = `<b>${share}%</b>of this answer is our instructions to the model, sent before ${example ? 'the' : 'your'} question.`;
  } else $('#fact').innerHTML = '';
  drawMinute();
}

function drawMinute() {
  const used = INFO.minute_used || 0, left = Math.max(0, INFO.cap - used), el = $('#minute');
  if (!used) { el.textContent = ''; el.classList.remove('low'); return; }
  const low = left < 3600;
  el.classList.toggle('low', low);
  el.innerHTML = `this minute: ${fmt(used)} of ${fmt(INFO.cap)} tokens` +
    (low ? `<br>${fmt(left)} left; a recipe question with a tool needed ≈ 3,600 last time, so the next one may wait for the refill.` : '');
}

// ---------- markdown (the model writes lists, bold and tables) ----------
function inline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*])\*([^*\s][^*]*?)\*/g, '$1<em>$2</em>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');
}
function md(text) {
  const lines = String(text).split('\n'), out = [];
  let list = null, table = [];
  const flushList = () => { if (list) { out.push(`<${list.tag}>${list.items.map(i => `<li>${inline(i)}</li>`).join('')}</${list.tag}>`); list = null; } };
  const flushTable = () => {
    if (!table.length) return;
    const rows = table.filter(r => !/^\s*\|?\s*:?-{2,}/.test(r)).map(r => r.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim()));
    out.push('<table>' + rows.map((r, i) => '<tr>' + r.map(c => i ? `<td>${inline(c)}</td>` : `<th>${inline(c)}</th>`).join('') + '</tr>').join('') + '</table>');
    table = [];
  };
  for (const line of lines) {
    if (/^\s*\|.*\|\s*$/.test(line)) { flushList(); table.push(line); continue; }
    flushTable();
    const ul = line.match(/^\s*[-*+]\s+(.*)/), ol = line.match(/^\s*\d+[.)]\s+(.*)/);
    if (ul || ol) {
      const tag = ul ? 'ul' : 'ol';
      if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
      list.items.push((ul || ol)[1]); continue;
    }
    flushList();
    const h = line.match(/^\s*#{1,6}\s+(.*)/);
    if (h) out.push(`<p><strong>${inline(h[1])}</strong></p>`);
    else if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  flushList(); flushTable();
  return out.join('');
}

// ---------- answer words coloured by where they came from ----------
function numbersIn(v, acc = []) {
  if (typeof v === 'number') acc.push(v);
  else if (Array.isArray(v)) v.forEach(x => numbersIn(x, acc));
  else if (v && typeof v === 'object') Object.values(v).forEach(x => numbersIn(x, acc));
  return acc;
}
function colourSources(el, result) {
  const calls = result.tool_calls.filter(c => !c.error && !c.name.includes('://'));
  const nums = calls.flatMap(c => numbersIn(c.result).map(n => ({ n, tool: c.name })));
  const chunkText = result.chunks.map(c => c.text.toLowerCase()).join('\n');
  const words = new Set(result.chunks.map(c => c.title));
  calls.forEach(c => {
    const ing = c.args?.ingredients, names = Array.isArray(ing) ? ing.map(i => i?.name) : ing && typeof ing === 'object' ? Object.keys(ing) : [c.args?.ingredient];
    names.filter(Boolean).forEach(n => { if (chunkText.includes(String(n).toLowerCase())) words.add(String(n)); });
  });
  const wordList = [...words].filter(w => w && w.length > 2).sort((a, b) => b.length - a.length).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const re = new RegExp(`(\\d+(?:[.,]\\d+)?)${wordList.length ? `|\\b(${wordList.join('|')})\\b` : ''}`, 'gi');
  const used = { recipe: false, tools: new Set() };
  const walk = node => {
    if (node.nodeType === 3) {
      const t = node.textContent; let m, last = 0, frag = null;
      re.lastIndex = 0;
      while ((m = re.exec(t))) {
        let cls = null;
        if (m[1]) {
          const v = parseFloat(m[1].replace(',', '.')), dec = (m[1].split(/[.,]/)[1] || '').length;
          const hit = nums.find(x => Math.abs(x.n - v) < 1e-9 || Math.abs(+x.n.toFixed(dec) - v) < 1e-9 && dec > 0);
          if (hit) { cls = 'fromt'; used.tools.add(hit.tool); }
        } else { cls = 'fromc'; used.recipe = true; }
        if (!cls) continue;
        frag = frag || document.createDocumentFragment();
        frag.append(t.slice(last, m.index));
        const s = document.createElement('span'); s.className = cls; s.textContent = m[0]; frag.append(s);
        last = m.index + m[0].length;
      }
      if (frag) { frag.append(t.slice(last)); node.replaceWith(frag); }
    } else if (node.nodeType === 1 && !/^(CODE|SPAN)$/.test(node.tagName)) [...node.childNodes].forEach(walk);
  };
  walk(el);
  const keys = [];
  if (used.recipe) keys.push('<span><i style="background:var(--blue)"></i>from the recipe</span>');
  used.tools.forEach(t => keys.push(`<span><i style="background:var(--amber)"></i>from ${esc(t)}</span>`));
  return keys.length ? `<div class="key2">${keys.join('')}</div>` : '';
}

// ---------- the chat ----------
function stepLine(turn) {
  if (turn.parts || turn.error) return '';
  const waits = { queue: 'waiting for the question before yours', budget: "waiting for the model's minute budget to refill" };
  const last = turn.steps[turn.steps.length - 1];
  if (last && waits[last.node]) return `<div class="steps"><span class="now">${waits[last.node]}…</span></div>`;
  const done = turn.steps.filter(s => !waits[s.node]).map(s => {
    let t = STEP_NAMES[s.node] || s.node;
    if (s.node === 'rewrite') return '';
    if (s.node === 'router' && s.route) t += `: ${s.route}`;
    if (s.node === 'retrieve' && s.chunks) t += `: ${s.chunks.map(c => c.title).join(', ') || 'nothing found'}`;
    if (s.node === 'tool' && s.calls) t += `: ${s.calls.map(c => c.name).join(', ') || 'none'}`;
    return `<span class="done">${esc(t)} ✓</span>`;
  });
  const next = turn.answer ? 'answer' : turn.steps.length ? 'next step' : 'router';
  return `<div class="steps">${done.join('')}<span class="now">${next}…</span></div>`;
}

function turnHTML(turn, i) {
  const r = turn.result;
  let html = `<article class="turn" data-i="${i}"><h2 class="q">${esc(turn.q)}</h2>`;
  if (turn.standalone && turn.standalone.toLowerCase() !== turn.q.toLowerCase())
    html += `<div class="as">understood as: <i>${esc(turn.standalone)}</i></div>`;
  html += stepLine(turn);
  if (turn.error) return html + `<div class="a err">Something went wrong: ${esc(turn.error)}</div></article>`;
  html += `<div class="a${r ? '' : ' cursor'}">${md(turn.answer)}</div>`;
  if (!r) return html + '</article>';
  html += '<div class="keyslot"></div>';
  const t = r.telemetry;
  html += `<div class="meta">${fmt(t.prompt_tokens + t.completion_tokens)} tokens · ${t.ttft_ms ? 'backend TTFT ' + secs(t.ttft_ms) + ' · ' : ''}total ${secs(t.latency_ms)} · route ${esc(r.route)}</div>`;
  const used = r.chunks.map(c => `<div><b>chunk</b><span>${esc(c.title)} · ${esc(c.section)} · score ${c.score.toFixed(2)}</span></div>`)
    .concat(r.tool_calls.map(c => `<div><b>${c.name.includes('://') ? 'pantry' : 'MCP'}</b><code>${esc(c.name.includes('://') ? c.name : `${c.name}(${argLine(c.args)})`)}${c.error ? ' → error' : ''}</code></div>`));
  if (used.length) html += `<div class="used">${used.join('')}</div>`;
  html += `<div class="acts"><button class="pick ${shown === i ? 'on' : ''}" data-act="jar">${shown === i ? 'In the jar' : 'Show in jar'}</button><button data-act="details">${turn.open ? 'Hide details' : 'Sources and details'}</button></div>`;
  if (turn.open) html += detailsHTML(r, turn.parts);
  return html + '</article>';
}

function argLine(args) {
  // short form for the chat line; the full arguments are under "Sources and details"
  return Object.entries(args || {}).map(([k, v]) => Array.isArray(v) ? `${k}: ${v.length} items`
    : v && typeof v === 'object' ? `${k}: ${Object.keys(v).length} items` : `${k}=${v}`).join(', ');
}

function detailsHTML(r, parts) {
  const t = r.telemetry, ttft = t.ttft_ms || 0;
  const chunks = r.chunks.map(c => `<div><h5>${esc(c.title)}</h5><span class="note">section ${esc(c.section)} · score ${c.score.toFixed(2)}</span><pre>${esc(c.text)}</pre></div>`).join('');
  const tools = r.tool_calls.map(c => `<div><h5>${esc(c.name)}</h5><pre>${esc(JSON.stringify(c.args || {}, null, 1))}\n→ ${esc(c.error ? 'error: ' + c.error : JSON.stringify(c.result, null, 1))}</pre></div>`).join('');
  const timing = t.latency_ms ? `<div><h5>Time</h5><div class="timing"><i style="flex:${ttft};background:var(--blue)"></i><i style="flex:${Math.max(0, t.latency_ms - ttft)};background:#d9d4c7"></i></div>
    <span class="note">${ttft ? `blue: ${secs(ttft)} until the first answer word (backend TTFT, measured in the agent) · ` : ''}total ${secs(t.latency_ms)} · model ${esc(t.model)}</span></div>` : '';
  const note = parts ? `<div class="note">Token totals are Groq's real numbers. Groq does not report them per part, so the split in the jar (≈) is estimated from the characters each step sent. Click a row of the legend to read the real text behind it.</div>` : '';
  return `<div class="details">${chunks}${tools}${timing}${note}</div>`;
}

function drawChat() {
  const chat = turns.length > 0;
  document.body.classList.toggle('empty', !chat);
  $('#hero').hidden = chat; $('#chat').hidden = !chat;
  const box = $('#turns');
  box.innerHTML = turns.map(turnHTML).join('');
  box.querySelectorAll('.turn').forEach(el => {
    const turn = turns[+el.dataset.i];
    if (turn.result) el.querySelector('.keyslot').outerHTML = colourSources(el.querySelector('.a'), turn.result);
  });
  const last = turns.findLast?.(t => t.parts) || [...turns].reverse().find(t => t.parts);
  $('#est').textContent = last ? `≈ ${fmt(last.parts.system)} tokens of instructions in the last answer${last.result.tool_calls.some(c => !c.name.includes('://')) ? ', its tool list included' : ''}` : '';
}

function scrollDown() { const s = $('#scroll'); s.scrollTop = s.scrollHeight; }

// ---------- asking ----------
async function ask(q) {
  q = q.trim();
  if (!q || busy) return;
  busy = true; document.querySelectorAll('[data-ask]').forEach(f => f.classList.add('busy'));
  // the last answered turns go along, so the server can turn a follow-up ("and for 2?") into a full question
  const history = turns.filter(t => t.result).slice(-3).map(t => ({ q: t.q, a: t.answer.slice(0, 400) }));
  const turn = { q, steps: [], answer: '', result: null, parts: null, error: null, open: false, standalone: null };
  turns.push(turn); shown = turns.length - 1; peekKey = null;
  drawChat(); drawJar(); scrollDown();
  try {
    const res = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: q, history }) });
    if (!res.ok) throw new Error(`the server said ${res.status}`);
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let cut;
      while ((cut = buf.indexOf('\n\n')) >= 0) {
        const block = buf.slice(0, cut); buf = buf.slice(cut + 2);
        const ev = (block.match(/^event: (.*)$/m) || [])[1], data = JSON.parse((block.match(/^data: (.*)$/m) || [])[1] || 'null');
        if (ev === 'step') { turn.steps.push(data); if (data.node === 'rewrite') turn.standalone = data.question; }
        else if (ev === 'token') turn.answer += data;
        else if (ev === 'error') turn.error = data;
        else if (ev === 'done') { turn.result = data; turn.answer = data.answer; turn.parts = data.parts; INFO.minute_used = data.minute_used; }
        drawChat(); if (ev !== 'token' || !turn.parts) drawJar(); scrollDown();
      }
    }
    if (!turn.result && !turn.error) turn.error = 'the answer stopped before it was complete';
  } catch (e) {
    turn.error = String(e.message || e);
  }
  busy = false; document.querySelectorAll('[data-ask]').forEach(f => f.classList.remove('busy'));
  drawChat(); drawJar(); scrollDown();
  if (!drawerOpen()) $('#chat input').focus();
}

// ---------- menu ----------
function drawMenu() {
  $('#menu').innerHTML = `<h4>The jar</h4><p>One answer measured against the free tier's ${fmt(INFO.cap)} tokens a minute. Totals are Groq's real numbers; the split per part is estimated. The agent answers each question alone; for a follow-up, one small extra call first rewrites it into a full question from the last three turns (the "earlier messages" layer).</p>
    <h4>Model</h4><p><code>${esc(INFO.model)}</code> on Groq, one model for every step. MCP server: abroad-pantry.</p>`;
}

// ---------- events ----------
document.addEventListener('submit', e => {
  if (!e.target.matches('[data-ask]')) return;
  e.preventDefault();
  const input = e.target.querySelector('input'); const q = input.value; input.value = ''; ask(q);
});
document.addEventListener('click', e => {
  const ex = e.target.closest('[data-q]'); if (ex) return ask(ex.dataset.q);
  const leg = e.target.closest('.leg button'); if (leg && !leg.disabled) { peekKey = peekKey === leg.dataset.k ? null : leg.dataset.k; return drawJar(); }
  const act = e.target.closest('[data-act]');
  if (act) {
    const i = +act.closest('.turn').dataset.i;
    if (act.dataset.act === 'jar') { shown = i; peekKey = null; drawJar(); }
    else turns[i].open = !turns[i].open;
    return drawChat();
  }
  const t = e.target.closest('[data-try]'); if (t) { closeDrawer(); return ask(t.dataset.try); }
  if (e.target.closest('#open-pantry, #athome, [data-open-pantry]')) { $('#menu').hidden = true; return openDrawer(); }
  if (e.target.closest('#close-pantry, #scrim')) return closeDrawer();
  if (e.target.closest('#reset')) return resetPantry();
  const sg = e.target.closest('.sugg button'); if (sg) { $('#add-name').value = sg.dataset.n; drawSuggestions(); return $('#add-amount').focus(); }
  const rm = e.target.closest('.item .rm'); if (rm) { PANTRY.items.splice(+rm.dataset.i, 1); return savePantry({ items: PANTRY.items }); }
  const kb = e.target.closest('.kit button'); if (kb) {
    const k = new Set(PANTRY.kitchen); k.has(kb.dataset.k) ? k.delete(kb.dataset.k) : k.add(kb.dataset.k);
    return savePantry({ kitchen: PANTRY.equipment.filter(x => k.has(x)) });
  }
  if (e.target.closest('#new')) { if (busy) return; turns = []; shown = -1; peekKey = null; drawChat(); drawJar(); $('#hero input').focus(); return; }
  if (e.target.closest('#more')) { const m = $('#menu'); m.hidden = !m.hidden; $('#more').setAttribute('aria-expanded', String(!m.hidden)); return; }
  if (!e.target.closest('#menu')) $('#menu').hidden = true;
});
addEventListener('keydown', e => { if (e.key === 'Escape' && drawerOpen()) closeDrawer(); });

// ---------- the pantry drawer: the user's own pantry and kitchen, read by the MCP tools on every call ----------
let PANTRY = null, justAdded = null;
const drawerOpen = () => $('#drawer').classList.contains('open');
const qty = (a, u) => `${+(+a).toFixed(2)}${u === 'piece' ? '' : ' ' + u}`;

function openDrawer() {
  $('#drawer').classList.add('open'); $('#drawer').setAttribute('aria-hidden', 'false'); $('#scrim').hidden = false;
  setTimeout(() => $('#add-name').focus(), 250);
}
function closeDrawer() {
  $('#drawer').classList.remove('open'); $('#drawer').setAttribute('aria-hidden', 'true'); $('#scrim').hidden = true;
}

async function loadPantry() {
  PANTRY = await (await fetch('/api/pantry')).json();
  $('#add-unit').innerHTML = PANTRY.units.map(u => `<option>${esc(u)}</option>`).join('');
  drawPantry();
}

async function savePantry(change, added) {
  try {
    const res = await fetch('/api/pantry', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(change) });
    const data = await res.json();
    if (!res.ok) { hint(data.error, true); return false; }
    PANTRY = data; justAdded = added || null;
    drawPantry();
    const sv = $('#saved'); sv.textContent = 'saved · used from your next question'; sv.style.opacity = 1;
    clearTimeout(savePantry.t); savePantry.t = setTimeout(() => sv.style.opacity = 0, 2600);
    return true;
  } catch (e) { hint('Could not save: ' + (e.message || e), true); return false; }
}

async function resetPantry() {
  PANTRY = await (await fetch('/api/pantry/reset', { method: 'POST' })).json();
  justAdded = null; drawPantry(); hint('Back to the demo pantry and kitchen.');
}

function hint(text, err) { const h = $('#add-hint'); h.textContent = text || ''; h.classList.toggle('err', !!err); }

function drawSuggestions() {
  const have = new Set(PANTRY.items.map(i => i.name.toLowerCase())), typed = $('#add-name').value.trim().toLowerCase();
  const pick = PANTRY.suggestions.filter(n => n !== 'water' && !have.has(n) && n !== typed && (!typed || n.includes(typed))).slice(0, typed ? 8 : 10);
  $('#sugg').innerHTML = pick.map(n => `<button type="button" data-n="${esc(n)}">${esc(n)}</button>`).join('');
}

function drawPantry() {
  const items = PANTRY.items;
  $('#pantry-count').textContent = items.length;
  $('#list-title').textContent = items.length ? `At home · ${items.length} item${items.length === 1 ? '' : 's'}` : 'At home';
  $('#items').innerHTML = items.length ? items.map((it, i) => `<div class="item${justAdded && justAdded === it.name.toLowerCase() ? ' new' : ''}">
      <span class="nm" title="${esc(it.name)}">${esc(it.name)}</span>
      <input data-i="${i}" value="${+(+it.amount).toFixed(2)}" inputmode="decimal" aria-label="Amount of ${esc(it.name)}">
      <select data-i="${i}" aria-label="Unit of ${esc(it.name)}">${PANTRY.units.map(u => `<option${u === it.unit ? ' selected' : ''}>${esc(u)}</option>`).join('')}</select>
      <button class="rm" data-i="${i}" aria-label="Remove ${esc(it.name)}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg></button>
    </div>`).join('') : '<div class="none">Nothing yet. Add what is in your fridge and cupboards.</div>';
  const kit = new Set(PANTRY.kitchen);
  $('#kit').innerHTML = PANTRY.equipment.map(k => `<button type="button" data-k="${esc(k)}" class="${kit.has(k) ? 'on' : ''}" aria-pressed="${kit.has(k)}">${esc(k)}</button>`).join('');
  const arrow = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M7 17L17 7M9 7h8v8"/></svg>';
  $('#try').innerHTML = ['What can I cook with what I have in my pantry?', 'Do I have enough at home to make chapati?', 'Do I have the kitchen equipment for banitsa?']
    .map(q => `<button type="button" data-try="${esc(q)}">${arrow}${esc(q)}</button>`).join('');
  $('#source').textContent = PANTRY.is_demo ? 'Demo data from the repo' : 'Your own pantry, saved on this computer';
  drawSuggestions();
  const names = items.map(i => i.name);
  $('#athome').hidden = false;
  $('#athome').innerHTML = names.length ? `At home: <b>${esc(names.slice(0, 5).join(', '))}</b>${names.length > 5 ? ` and ${names.length - 5} more` : ''}<u>Edit pantry</u>`
    : `Your pantry is empty.<u>Add what you have</u>`;
}

$('#add-name').addEventListener('input', drawSuggestions);
$('#add-form').addEventListener('submit', async e => {
  e.preventDefault();
  const name = $('#add-name').value.trim(), raw = $('#add-amount').value.trim().replace(',', '.'), unit = $('#add-unit').value;
  if (!name) { hint('Type an ingredient first.', true); return $('#add-name').focus(); }
  const amount = raw === '' ? 1 : Number(raw);
  if (!(amount > 0)) { hint('The amount must be a number above 0.', true); return $('#add-amount').focus(); }
  if (await savePantry({ items: [...PANTRY.items, { name, amount, unit }] }, name.toLowerCase())) {
    hint(`Added ${qty(amount, unit)} ${name}.`);
    $('#add-name').value = ''; $('#add-amount').value = ''; drawSuggestions(); $('#add-name').focus();
  }
});
$('#items').addEventListener('change', e => {
  const i = +e.target.dataset.i, it = { ...PANTRY.items[i] };
  if (e.target.tagName === 'INPUT') {
    const v = Number(e.target.value.replace(',', '.'));
    if (!(v > 0)) { hint('The amount must be a number above 0. To take something out, use ×.', true); return drawPantry(); }
    it.amount = v;
  } else it.unit = e.target.value;
  const items = PANTRY.items.slice(); items[i] = it;
  savePantry({ items });
});
addEventListener('resize', () => INFO && drawJar());

async function refreshMinute() {
  if (!INFO || !INFO.minute_used) return;
  try { INFO.minute_used = (await (await fetch('/api/info')).json()).minute_used; drawMinute(); } catch {}
}
setInterval(refreshMinute, 10000);

(async () => {
  INFO = await (await fetch('/api/info')).json();
  $('#examples').innerHTML = INFO.examples.map(x => `<button data-q="${esc(x.q)}"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M7 17L17 7M9 7h8v8"/></svg><span class="q">${esc(x.q)}</span><span class="path ${x.path.includes('tool') ? 'tool' : ''}" title="the path this question is expected to take">${esc(x.path)}</span></button>`).join('');
  drawMenu(); drawChat(); drawJar();
  loadPantry();
  $('#hero input').focus();
})();
