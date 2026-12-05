// SmartStyle chatbot page.
// Sends messages to POST /api/chat with fetch() and draws the answer. The page never reloads.
const API = '/api/chat';
const TIMEOUT_MS = 15000;
const START_CHIPS = ['I have a navy blue shirt', 'Maroon kurta for a party', 'What goes with black jeans?', 'Olive jacket for winter'];

const $ = id => document.getElementById(id);
const feed = $('feed'), input = $('input'), sendBtn = $('send'), chips = $('chips');
const selects = { occasion: $('occasion'), season: $('season'), gender: $('gender') };
let sessionId = makeId();     // a new id per chat: the server keeps the conversation under this id
let busy = false;

function makeId() {
  const rnd = (window.crypto && crypto.randomUUID) ? crypto.randomUUID().replace(/-/g, '') : Date.now().toString(36) + Math.random().toString(36).slice(2);
  return 's_' + rnd;
}
const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const safeHex = h => /^#[0-9a-f]{6}$/i.test(h) ? h : '#999999';
const scrollDown = () => { feed.scrollTop = feed.scrollHeight; };

// ---------- drawing ----------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;      // textContent (not innerHTML) keeps the page safe from injected HTML
  return e;
}
function bubble(kind, text) {
  const b = el('div', 'msg ' + kind, text);
  feed.appendChild(b); scrollDown(); return b;
}
function lookCard(data) {
  const r = data.recommendations, card = el('article', 'look');
  const pal = el('div', 'palette');
  data.palette.forEach(p => {
    const s = el('div');
    const chip = el('div', 'chip'); chip.style.background = safeHex(p.hex); chip.title = p.hex;
    s.append(chip, el('b', '', p.label), el('small', '', cap(p.name) + ' · ' + p.hex));
    pal.appendChild(s);
  });
  card.appendChild(pal);
  const picks = el('div', 'picks');
  [['Bottoms', r.bottoms], ['Tops', r.tops], ['Layers', r.layers], ['Shoes', r.shoes], ['Accessories', r.accessories]].forEach(([title, list]) => {
    if (!list || !list.length) return;
    const box = el('div', 'pick'), ul = el('ul');
    list.forEach(x => ul.appendChild(el('li', '', x)));
    box.append(el('h3', '', title), ul); picks.appendChild(box);
  });
  card.append(picks, el('span', 'tag', r.relation));
  feed.appendChild(card); scrollDown();
}
function showChips(list) {
  chips.replaceChildren();
  (list || []).forEach(t => {
    const b = el('button', '', t); b.type = 'button'; b.disabled = busy;
    b.addEventListener('click', () => send(t));
    chips.appendChild(b);
  });
}
function syncContext(c) {                              // fill the side panel and the drop-downs from what the server remembers
  $('mItem').textContent = c.item ? cap(c.item) : 'Not set yet';
  $('mOccasion').textContent = c.occasion ? cap(c.occasion) : 'Any';
  $('mSeason').textContent = c.season ? cap(c.season) : 'Any';
  selects.occasion.value = c.occasion || ''; selects.season.value = c.season || ''; selects.gender.value = c.gender || '';
}
function setBusy(v) {
  busy = v; sendBtn.disabled = v; input.disabled = v;
  $('newChat').disabled = v;
  Object.values(selects).forEach(select => { select.disabled = v; });
  $('chat-status').textContent = v ? 'SmartStyle is preparing a reply.' : '';
  chips.querySelectorAll('button').forEach(b => b.disabled = v);
  if (!v) input.focus();
}

// ---------- talking to the server ----------
async function post(url, body) {
  const ctl = new AbortController(), timer = setTimeout(() => ctl.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctl.signal });
    let data = null;
    try { data = await res.json(); } catch (_) { /* not JSON */ }
    if (!res.ok) throw new Error((data && data.error) || 'The server returned an error (' + res.status + '). Please try again.');
    return data;
  } catch (err) {
    if (err.name === 'AbortError') throw new Error('The server took too long to answer. Please try again.');
    if (err instanceof TypeError) throw new Error('Cannot reach the server. Check that it is running and try again.');
    throw err;
  } finally { clearTimeout(timer); }
}

async function send(text) {
  text = (text || '').trim();
  if (busy) return;
  if (!text) { input.focus(); return; }                // empty messages are never sent
  setBusy(true);
  bubble('user', text); input.value = '';
  const typing = el('div', 'typing'); typing.setAttribute('aria-hidden', 'true');
  typing.append(el('i'), el('i'), el('i')); feed.appendChild(typing); scrollDown();
  try {
    const data = await post(API, { message: text, session_id: sessionId,
      occasion: selects.occasion.value, season: selects.season.value, gender: selects.gender.value });
    typing.remove();
    bubble('bot', data.response);
    if (data.recommendations && data.palette.length) lookCard(data);
    syncContext(data.context);
    showChips(data.suggestions);
  } catch (err) {
    typing.remove();
    bubble('bot error', err.message);
    input.value = text;
  } finally { setBusy(false); }
}

function welcome() {
  feed.replaceChildren();
  bubble('bot', 'What are you styling? Try “navy blue shirt” and I’ll suggest pieces and colours to go with it.');
  syncContext({}); showChips(START_CHIPS);
}

async function newChat() {
  if (busy || !window.confirm('Start a new chat and clear this conversation?')) return;
  const old = sessionId;
  sessionId = makeId();
  welcome();
  try { await post('/api/chat/reset', { session_id: old }); } catch (_) { /* the old session is simply left unused */ }
  input.focus();
}

// ---------- events ----------
$('composer').addEventListener('submit', e => { e.preventDefault(); send(input.value); });   // Enter key and Send button
$('newChat').addEventListener('click', newChat);
// changing a drop-down while an outfit exists updates that outfit
selects.occasion.addEventListener('change', () => { if (selects.occasion.value && $('mItem').textContent !== 'Not set yet') send('Make it ' + selects.occasion.value); });
selects.season.addEventListener('change', () => { if (selects.season.value && $('mItem').textContent !== 'Not set yet') send('What about ' + selects.season.value + '?'); });
welcome();
const starterPiece = new URLSearchParams(location.search).get('piece');
if (starterPiece) input.value = starterPiece.trim().slice(0, input.maxLength);
