// SmartStyle chatbot page.
// Sends messages to POST /api/chat with fetch() and draws the answer. The page never reloads.
const API = '/api/chat';
const TIMEOUT_MS = 90000;       // AI mode can take a while (the server allows ~35 s per AI call + one retry)
const SLOW_MS = 6000;           // after this long we tell the user the AI is still working
const SOFT_LIMIT = 240;         // the character counter appears after this many characters
const STARTERS_OFFLINE = [          // simple rule-based mode: one garment + colour at a time
  ['A top', 'I have a navy blue shirt'],
  ['Traditional', 'Maroon kurta for a party'],
  ['A bottom', 'What goes with black jeans?'],
  ['Seasonal', 'Olive jacket for winter'],
];
const STARTERS_AI = [               // AI mode: any styling question
  ['Occasion', 'What should I wear to a wedding?'],
  ['Pairing', 'Style my navy blue shirt for a job interview'],
  ['Colour', 'Which colours suit a warm skin tone?'],
  ['Wardrobe', 'Help me build a capsule wardrobe on a budget'],
  ['Traditional', 'How do I style a maroon kurta for Eid?'],
  ['Tips', 'How can I make jeans look dressy?'],
];
const WELCOME = {
  offline: ['What are you styling today?', 'Tell me one piece and its colour. I’ll suggest what to wear with it and show you the colour palette.', 'Describe a garment, e.g. navy blue shirt'],
  ai: ['Ask me anything about style', 'Outfits for any occasion, colours that suit you, what to wear with a piece you own, or how to build a wardrobe. Just chat like you would with a stylist.', 'Ask a style question or describe what you own…'],
};
const PREFS = {
  occasion: { label: 'Occasion', options: [['', 'Any'], ['casual', 'Casual'], ['formal', 'Formal'], ['party', 'Party']] },
  season:   { label: 'Season',   options: [['', 'Any'], ['summer', 'Summer'], ['winter', 'Winter']] },
  gender:   { label: 'Style',    options: [['', 'Any'], ['men', 'Men’s'], ['women', 'Women’s']] },
};

const $ = id => document.getElementById(id);
const feed = $('feed'), input = $('input'), sendBtn = $('send'), chips = $('chips');
const prefs = { occasion: '', season: '', gender: '' };      // the user's drop-down choices (sent with every message)
const coarsePointer = window.matchMedia('(pointer: coarse)').matches;   // phones: don't pop the keyboard open after every reply
let sessionId = makeId();     // a new id per chat: the server keeps the conversation under this id
let busy = false, started = false, hasItem = false, toastTimer = null, aiOn = false;

function makeId() {
  const rnd = (window.crypto && crypto.randomUUID) ? crypto.randomUUID().replace(/-/g, '') : Date.now().toString(36) + Math.random().toString(36).slice(2);
  return 's_' + rnd;
}
const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
const safeHex = h => /^#[0-9a-f]{6}$/i.test(h) ? h : '#999999';

// ---------- small helpers ----------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;      // textContent (not innerHTML) keeps the page safe from injected HTML
  return e;
}
function button(cls, text, onClick) {
  const b = el('button', cls, text); b.type = 'button';
  if (onClick) b.addEventListener('click', onClick);
  return b;
}
function toast(msg) {
  const t = $('toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2200);
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; }
  catch (_) {                                         // older browsers / non-secure pages
    const ta = el('textarea'); ta.value = text; ta.style.cssText = 'position:fixed;opacity:0;top:0;left:0';
    document.body.appendChild(ta); ta.select();
    let ok = false; try { ok = document.execCommand('copy'); } catch (__) { /* ignore */ }
    ta.remove(); return ok;
  }
}
const scrollDown = () => { feed.scrollTop = feed.scrollHeight; };
function scrollToReply(node) {                        // long outfit cards: show the start of the answer, not the end
  const needsTop = feed.scrollHeight - node.offsetTop > feed.clientHeight;
  feed.scrollTop = needsTop ? Math.max(0, node.offsetTop - 12) : feed.scrollHeight;
}

// ---------- drawing ----------
function inline(parent, s) {                          // **bold** and *italic*, built with DOM nodes (never innerHTML)
  const rx = /(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g;
  let last = 0, m;
  while ((m = rx.exec(s))) {
    if (m.index > last) parent.append(s.slice(last, m.index));
    const tok = m[0];
    parent.append(tok.startsWith('**') ? el('strong', '', tok.slice(2, -2)) : el('em', '', tok.slice(1, -1)));
    last = m.index + tok.length;
  }
  if (last < s.length) parent.append(s.slice(last));
}
function renderRich(box, text) {                      // paragraphs, - bullets, 1. numbered lists, **bold**
  let list = null, para = null;
  text.replace(/\r/g, '').split('\n').forEach(line => {
    const t = line.trim();
    if (!t) { list = para = null; return; }
    const head = t.match(/^#{1,6}\s+(.*)$/), bullet = t.match(/^([-*•])\s+(.*)$/), num = t.match(/^\d+[.)]\s+(.*)$/);
    if (bullet || num) {
      const tag = bullet ? 'ul' : 'ol';
      if (!list || list.tagName.toLowerCase() !== tag) { list = el(tag); box.appendChild(list); para = null; }
      const li = el('li'); inline(li, bullet ? bullet[2] : num[1]); list.appendChild(li);
    } else {
      list = null;
      if (!para || head) { para = el('p'); box.appendChild(para); } else para.append(document.createElement('br'));
      if (head) { para.appendChild(el('strong', '', head[1])); para = null; } else inline(para, t);
    }
  });
}
function bubble(kind, text, quiet) {
  const b = el('div', 'msg ' + kind + (kind.startsWith('bot') ? ' rich' : ''));
  if (kind.startsWith('bot')) renderRich(b, text); else b.textContent = text;
  feed.appendChild(b); if (!quiet) scrollDown(); return b;
}
function metaLine(mode) {                             // tiny label under a bot message
  const text =" ";
  if (text) feed.appendChild(el('div', 'meta', text));
}
function errorBubble(message, retryText) {
  const b = el('div', 'msg bot error');
  b.append(el('span', '', message), button('btn small', 'Try again', () => { b.remove(); send(retryText, true); }));
  feed.appendChild(b); scrollDown();
}
function outfitText(data) {                           // plain-text version of the outfit, for the Copy button
  const r = data.recommendations, lines = [data.response, ''];
  [['Bottoms', r.bottoms], ['Tops', r.tops], ['Layers', r.layers], ['Shoes', r.shoes], ['Accessories', r.accessories]]
    .forEach(([t, l]) => { if (l && l.length) lines.push(t + ': ' + l.join(', ')); });
  lines.push('Palette: ' + data.palette.map(p => p.label + ' ' + cap(p.name) + ' ' + p.hex).join(' | '));
  if (r.relation) lines.push('Colour relationship: ' + r.relation);
  return lines.join('\n');
}
function swatchBtn(label, name, hex) {                // tap to copy the colour code
  const sw = button('swatch', '', async () => toast(await copyText(hex) ? 'Copied ' + hex : 'Could not copy'));
  sw.setAttribute('aria-label', label + ': ' + cap(name) + ', ' + hex + '. Copy colour code');
  const chip = el('div', 'chip'); chip.style.background = safeHex(hex);
  sw.append(chip, el('b', '', label), el('small', '', cap(name) + ' · ' + hex));
  return sw;
}
function lookText(look) {
  const lines = [look.title, ...look.pieces.map(p => p.slot + ': ' + p.item + ' (' + cap(p.colour) + ' ' + p.hex + ')')];
  if (look.why) lines.push('', look.why);
  return lines.join('\n');
}
function lookBlock(look) {                            // one AI outfit idea: any number of pieces, each with its own colour
  const card = el('article', 'look'), head = el('div', 'look-head'), pal = el('div', 'palette flex'), ul = el('ul', 'pieces');
  head.append(el('h3', '', look.title), button('mini', 'Copy look', async () => toast(await copyText(lookText(look)) ? 'Look copied' : 'Could not copy')));
  look.pieces.forEach(p => {
    pal.appendChild(swatchBtn(p.slot, p.colour, p.hex));
    const li = el('li'); li.append(el('b', '', p.slot + ': '), document.createTextNode(p.item)); ul.appendChild(li);
  });
  card.append(head, pal, el('p', 'swatch-hint', 'Tap a colour to copy its code.'), ul);
  if (look.why) card.appendChild(el('p', 'look-why', look.why));
  if (look.relation) card.appendChild(el('span', 'tag', look.relation));
  return card;
}
function lookCard(data) {
  const r = data.recommendations, card = el('article', 'look');
  const head = el('div', 'look-head');
  head.append(el('h3', '', 'Your outfit'),
    button('mini', 'Copy outfit', async () => toast(await copyText(outfitText(data)) ? 'Outfit copied' : 'Could not copy')));
  const pal = el('div', 'palette');
  data.palette.forEach(p => pal.appendChild(swatchBtn(p.label, p.name, p.hex)));
  const picks = el('div', 'picks');
  [['Bottoms', r.bottoms], ['Tops', r.tops], ['Layers', r.layers], ['Shoes', r.shoes], ['Accessories', r.accessories]].forEach(([title, list]) => {
    if (!list || !list.length) return;
    const box = el('div', 'pick'), ul = el('ul');
    list.forEach(x => ul.appendChild(el('li', '', x)));
    box.append(el('h3', '', title), ul); picks.appendChild(box);
  });
  card.append(head, pal, el('p', 'swatch-hint', 'Tap a colour to copy its code.'), picks);
  if (r.relation) card.appendChild(el('span', 'tag', r.relation));
  feed.appendChild(card);
}
function showChips(list) {
  chips.replaceChildren();
  (list || []).forEach(t => { const b = button('', t, () => send(t)); b.disabled = busy; chips.appendChild(b); });
}

// ---------- preferences (one-tap pill buttons instead of drop-downs) ----------
function buildPrefs() {
  const host = $('prefs');
  Object.entries(PREFS).forEach(([key, cfg]) => {
    const group = el('fieldset', 'prefgroup'), row = el('div', 'seg');
    group.appendChild(el('legend', '', cfg.label));
    cfg.options.forEach(([value, label]) => {
      const lab = el('label'), radio = el('input');
      radio.type = 'radio'; radio.name = key; radio.value = value;
      radio.addEventListener('change', () => onPref(key, value));
      lab.append(radio, el('span', '', label)); row.appendChild(lab);
    });
    group.appendChild(row); host.appendChild(group);
  });
  renderPrefs();
}
function renderPrefs() {
  document.querySelectorAll('#prefs input').forEach(r => { r.checked = prefs[r.name] === r.value; });
}
function onPref(key, value) {
  prefs[key] = value; renderPrefs();
  if (!value || busy) return;
  if (hasItem && key === 'occasion') send('Make it ' + value);          // update the outfit that is already on screen
  else if (hasItem && key === 'season') send('What about ' + value + '?');
  else toast('Saved. I’ll use it for your next outfit.');
}

// ---------- state shown around the chat ----------
function syncContext(c) {                              // fill the side panel and the preference buttons from what the server remembers
  c = c || {};
  hasItem = !!c.item;
  prefs.occasion = c.occasion || ''; prefs.season = c.season || ''; prefs.gender = c.gender || '';
  renderPrefs();
  $('mItem').textContent = c.item ? cap(c.item) : 'Not set yet';
  $('mOccasion').textContent = c.occasion ? cap(c.occasion) : 'Any';
  $('mSeason').textContent = c.season ? cap(c.season) : 'Any';
  const bar = $('nowBar');                             // compact summary above the chat (shown on small screens, where the side panel is folded away)
  bar.hidden = !c.item;
  if (c.item) {
    bar.replaceChildren(document.createTextNode('Styling: '), el('b', '', cap(c.item)),
      document.createTextNode(' · ' + (c.occasion ? cap(c.occasion) : 'Any occasion') + ' · ' + (c.season ? cap(c.season) : 'Any season')));
  }
}
function setBusy(v) {
  busy = v; input.disabled = v; $('newChat').disabled = v;
  document.querySelectorAll('#prefs input').forEach(r => { r.disabled = v; });
  document.querySelectorAll('.starter').forEach(b => { b.disabled = v; });
  chips.querySelectorAll('button').forEach(b => { b.disabled = v; });
  $('chat-status').textContent = v ? 'SmartStyle is preparing a reply.' : '';
  updateComposer();
  if (!v && !coarsePointer) input.focus();
}
function updateComposer() {
  const len = input.value.length;
  sendBtn.disabled = busy || !input.value.trim();
  const c = $('count'); c.textContent = len >= SOFT_LIMIT ? len + '/' + input.maxLength : '';
  c.classList.toggle('warn', len >= input.maxLength - 10);
}
async function loadMode() {                            // little badge: is the AI switched on, or are we using the built-in rules?
  try {
    const h = await (await fetch('/api/health')).json(), ai = h.mode === 'ai', pill = $('modePill');
    pill.classList.toggle('ai', ai);
    $('modeText').textContent = ai ? 'AI stylist' + ({ gemini: ' · Gemini', claude: ' · Claude' }[h.provider] || '') : 'Offline mode';
    pill.title = ai ? 'Replies are written by an AI model.'
                    : 'Replies come from built-in style rules. Add an API key on the server to switch the AI on.';
    pill.hidden = false;
    aiOn = ai;
    input.placeholder = WELCOME[ai ? 'ai' : 'offline'][2];
    const card = feed.querySelector('.welcome');       // still on the first screen: show the right starters for this mode
    if (!started && card) card.replaceWith(buildWelcome());
  } catch (_) { /* no badge if the health check fails */ }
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

async function send(text, isRetry) {
  text = (text || '').trim();
  if (busy) return;
  if (!text) { input.focus(); return; }                // empty messages are never sent
  setBusy(true);
  if (!started) { started = true; const w = feed.querySelector('.welcome'); if (w) w.remove(); }
  if (!isRetry) bubble('user', text);
  input.value = ''; updateComposer();
  chips.replaceChildren();
  const typing = el('div', 'typing'), label = el('span', 't', 'Styling…');
  typing.setAttribute('aria-hidden', 'true'); typing.append(el('i'), el('i'), el('i'), label); feed.appendChild(typing); scrollDown();
  const slow = setTimeout(() => { label.textContent = 'Still working on it…'; }, SLOW_MS);
  try {
    const data = await post(API, { message: text, session_id: sessionId, occasion: prefs.occasion, season: prefs.season, gender: prefs.gender });
    typing.remove();
    const reply = bubble('bot', data.response, true);
    metaLine(data.mode);
    if (data.looks && data.looks.length) data.looks.forEach(l => feed.appendChild(lookBlock(l)));
    else if (data.recommendations && data.palette.length) lookCard(data);
    syncContext(data.context);
    showChips(data.suggestions);
    scrollToReply(reply);
  } catch (err) {
    typing.remove();
    errorBubble(err.message, text);
  } finally { clearTimeout(slow); setBusy(false); }
}

function buildWelcome() {
  const [title, intro] = WELCOME[aiOn ? 'ai' : 'offline'], w = el('section', 'welcome'), grid = el('div', 'starters');
  (aiOn ? STARTERS_AI : STARTERS_OFFLINE).forEach(([label, text]) => {
    const b = button('starter', '', () => send(text));
    b.append(el('small', '', label), el('span', '', text)); grid.appendChild(b);
  });
  w.append(el('h2', '', title), el('p', '', intro), grid, el('p', 'tip', 'Tip: set an occasion or season in Preferences for a better match.'));
  input.placeholder = WELCOME[aiOn ? 'ai' : 'offline'][2];
  return w;
}
function welcome() {
  feed.replaceChildren(); started = false;
  feed.appendChild(buildWelcome());
  syncContext({}); chips.replaceChildren(); updateComposer();
}

async function newChat() {
  if (busy) return;
  if (started && !window.confirm('Start a new chat and clear this conversation?')) return;   // nothing to lose on a fresh page, so no prompt
  const old = sessionId;
  sessionId = makeId();
  welcome();
  try { await post('/api/chat/reset', { session_id: old }); } catch (_) { /* the old session is simply left unused */ }
  if (!coarsePointer) input.focus();
}

// ---------- events ----------
$('composer').addEventListener('submit', e => { e.preventDefault(); send(input.value); });   // Enter key and Send button
input.addEventListener('input', updateComposer);
$('newChat').addEventListener('click', newChat);

buildPrefs();
if (window.matchMedia('(max-width: 860px)').matches) $('prefsBox').open = false;   // keep phones focused on the chat
welcome();
loadMode();
const starterPiece = new URLSearchParams(location.search).get('piece');
if (starterPiece) { input.value = starterPiece.trim().slice(0, input.maxLength); updateComposer(); }
if (!coarsePointer) input.focus();
