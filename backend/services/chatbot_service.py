"""Chatbot service: the layer between the API routes and the recommendation engine.

  main.py (routes)  ->  ChatbotService  ->  engine.py (offline rules)
                                        ->  Gemini API  (optional, free tier, only if GEMINI_API_KEY is set)
                                        ->  Claude API  (optional, only if ANTHROPIC_API_KEY is set)

With an AI key the bot works like a chat assistant (any styling question, multi-turn memory, 1-3 outfit "looks" with colour
palettes). If the AI is not configured, or any AI call fails (rate limit, timeout, bad JSON), the offline engine answers
instead, so the chatbot always replies.

It also stores the conversation of every session in memory (no database needed for the prototype).
"""
import json
import logging
import os
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .. import engine
from ..schemas import ChatRequest, ChatResponse, ConversationContext

log = logging.getLogger('colourmatch')
PROMPT_FILE = Path(__file__).resolve().parent.parent / 'prompt.txt'
MODEL = os.environ.get('MODEL', 'claude-sonnet-5-5')                    # Claude model (only used with ANTHROPIC_API_KEY)
DEFAULT_GEMINI_MODEL = 'gemini-3.5-flash-lite'                               # override with the GEMINI_MODEL environment variable
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
LLM_TIMEOUT_S, GEMINI_TIMEOUT_S, MAX_HISTORY = 30.0, 35.0, 40              # seconds per AI call; messages of memory sent to the AI
MAX_REPLY_CHARS, MAX_LOOKS, MAX_PIECES, MAX_SUGGESTIONS = 4000, 3, 6, 4
LOOK_SUGGESTIONS = ['Make it more formal', 'Show another look', 'What accessories suit this?']
HEX_RX = re.compile(r'^#[0-9A-Fa-f]{6}$')
DEFAULT_GEMINI_FALLBACK = 'gemini-3.1-flash-lite'                            # tried if the main model is busy
GEMINI_BUDGET_S = 75.0                                                       # total time; the page gives up at 90 s
RETRY_STATUS = {429, 500, 502, 503, 504}


def _obj(props: dict) -> dict:
    return {'type': 'OBJECT', 'properties': props, 'required': list(props), 'propertyOrdering': list(props)}


def _arr(items: dict) -> dict:
    return {'type': 'ARRAY', 'items': items}


_STR = {'type': 'STRING'}
RESPONSE_SCHEMA = _obj({                                                     # Gemini must answer in exactly this shape
    'reply': _STR,
    'looks': _arr(_obj({'title': _STR, 'pieces': _arr(_obj({'slot': _STR, 'item': _STR, 'colour': _STR, 'hex': _STR})),
                        'why': _STR, 'relation': _STR})),
    'suggestions': _arr(_STR),
    'focus': _STR,
})


def palette_labels(kind: str) -> list:
    """Expected palette labels for the user's garment kind in the ORIGINAL reply format (same names the offline engine uses)."""
    first = 'Top' if kind == 'top' else 'Your piece'
    return [first, engine.PARTNER[kind][1], 'Shoes', 'Extras']


@dataclass
class Session:
    ctx: engine.Context = field(default_factory=engine.Context)   # what the offline engine remembers
    history: list = field(default_factory=list)                    # messages, only used for the AI mode
    focus: str = ''                                                # what the AI says the user is styling, e.g. 'navy shirt'


class SessionStore:
    """Keeps sessions in memory. The oldest sessions are dropped when the limit is reached."""

    def __init__(self, max_sessions: int = 500):
        self.max_sessions, self._data = max_sessions, OrderedDict()

    def get(self, session_id: str) -> Session:
        if session_id not in self._data:
            self._data[session_id] = Session()
            while len(self._data) > self.max_sessions:
                self._data.popitem(last=False)
        self._data.move_to_end(session_id)
        return self._data[session_id]

    def reset(self, session_id: str) -> None:
        self._data.pop(session_id, None)

    def __len__(self):
        return len(self._data)


class ChatbotService:
    def __init__(self, store: Optional[SessionStore] = None):
        self.store = store or SessionStore()

    @staticmethod
    def ai_enabled() -> bool:
        return bool(os.environ.get('GEMINI_API_KEY') or os.environ.get('ANTHROPIC_API_KEY'))

    @staticmethod
    def ai_provider() -> str:
        """'gemini' wins if both keys are set (it is the free one)."""
        if os.environ.get('GEMINI_API_KEY'):
            return 'gemini'
        return 'claude' if os.environ.get('ANTHROPIC_API_KEY') else 'none'

    # ------------------------------------------------------------------ main entry
    def handle(self, req: ChatRequest) -> ChatResponse:
        session = self.store.get(req.session_id)
        prefs = {k: getattr(req, k) for k in ('occasion', 'season', 'gender')}
        mode = 'offline'
        reply = None
        if self.ai_enabled():
            # Keep the drop-down choices (and words typed in the message) in the session, exactly like the offline
            # engine does. Without this the side panel forgets the user's choices after every AI reply.
            for k, v in prefs.items():
                if v is not None:
                    setattr(session.ctx, k, v)
            engine.detect_prefs(req.message.lower(), session.ctx)
            try:
                reply, mode = self._ask_llm(req.message, session, prefs), 'ai'
                # Let the rules read the message too (their answer is thrown away), so that if the AI fails
                # on the next message they already know which garment a follow-up is about.
                engine.process(req.message, session.ctx, prefs)
            except Exception as exc:                                  # any AI problem -> use the offline engine
                log.warning('AI mode failed: %s: %s', type(exc).__name__, str(exc)[:300])
                mode = 'offline-fallback'
        if reply is None:
            session.focus = ''                                        # the offline engine now owns "what I remember"
            reply = engine.process(req.message, session.ctx, prefs)
        if mode == 'offline-fallback':                                # keep this turn in the AI's memory too
            session.history += [{'role': 'user', 'content': req.message},
                                {'role': 'assistant', 'content': json.dumps({'reply': reply['text']})}]
        elif reply.get('focus'):
            session.focus = reply['focus']
        summary = session.ctx.summary()
        if session.focus:
            summary['item'] = session.focus
        return ChatResponse(session_id=req.session_id, type=reply['type'], response=reply['text'],
                            recommendations=reply['recommendations'], palette=reply['palette'], looks=reply.get('looks', []),
                            context=ConversationContext(**summary), suggestions=reply['suggestions'], mode=mode)

    def reset(self, session_id: str) -> None:
        self.store.reset(session_id)

    # ------------------------------------------------------------------ optional AI mode
    def _ask_llm(self, message: str, session: Session, prefs: dict) -> dict:
        session.history.append({'role': 'user', 'content': message})
        msgs = session.history[-MAX_HISTORY:]
        while msgs and msgs[0]['role'] != 'user':
            msgs = msgs[1:]
        system = PROMPT_FILE.read_text(encoding='utf-8') + (
            f"\nUser choices (blank = not chosen): occasion={prefs['occasion'] or session.ctx.occasion}, "
            f"season={prefs['season'] or session.ctx.season}, gender={prefs['gender'] or session.ctx.gender}.")
        try:
            raw = self._call_gemini(system, msgs) if self.ai_provider() == 'gemini' else self._call_claude(system, msgs)
            data = parse_llm_reply(raw)
        except Exception:
            session.history.pop()
            raise
        session.history.append({'role': 'assistant', 'content': raw})
        return llm_to_reply(data, session.ctx)

    @staticmethod
    def _call_gemini(system: str, msgs: list) -> str:
        import httpx                                                  # imported here so offline mode never needs it
        main = os.environ.get('GEMINI_MODEL', DEFAULT_GEMINI_MODEL)
        backup = os.environ.get('GEMINI_FALLBACK_MODEL', DEFAULT_GEMINI_FALLBACK)
        headers = {'x-goog-api-key': os.environ['GEMINI_API_KEY']}    # key is sent in a header, never put in the URL or logged
        deadline, error = time.monotonic() + GEMINI_BUDGET_S, 'no attempt made'
        for attempt, model in enumerate((main, main, backup)):
            left = deadline - time.monotonic()
            if left < 5:
                break
            config = {'responseMimeType': 'application/json', 'responseSchema': RESPONSE_SCHEMA, 'maxOutputTokens': 8192}
            if model.startswith('gemini-3'):
                config['thinkingConfig'] = {'thinkingLevel': 'low'}   # a little reasoning gives better answers
            body = {
                'systemInstruction': {'parts': [{'text': system}]},
                'contents': [{'role': 'user' if m['role'] == 'user' else 'model', 'parts': [{'text': m['content']}]} for m in msgs],
                'generationConfig': config,
            }
            try:
                r = httpx.post(GEMINI_URL.format(model=model), json=body, headers=headers,
                               timeout=min(GEMINI_TIMEOUT_S, left))
                if r.status_code != 200:
                    error = f'{model} HTTP {r.status_code}: {r.text[:200]}'
                    if r.status_code in RETRY_STATUS or r.status_code == 404:
                        time.sleep(2 if attempt == 0 else 0)
                        continue
                    break                                             # bad key or bad request: retrying cannot help
                candidate = r.json()['candidates'][0]
                if candidate.get('finishReason', 'STOP') != 'STOP':
                    error = f"{model} stopped early: {candidate['finishReason']}"
                    continue
                return ''.join(p.get('text', '') for p in candidate['content']['parts'] if not p.get('thought'))
            except httpx.TransportError as exc:
                error = f'{model} {type(exc).__name__}'
        raise RuntimeError(error)

    @staticmethod
    def _call_claude(system: str, msgs: list) -> str:
        import anthropic                                              # imported here so offline mode never needs it
        client = anthropic.Anthropic(timeout=LLM_TIMEOUT_S, max_retries=0)   # key is read from ANTHROPIC_API_KEY
        for attempt in (1, 2):                                        # one retry
            try:
                return client.messages.create(model=MODEL, max_tokens=1800, system=system, messages=msgs).content[0].text
            except anthropic.APIError:
                if attempt == 2:
                    raise
        raise RuntimeError('Claude call failed')


# ---------------------------------------------------------------------- reading the AI's answer
def _text(value, limit: int) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ''


def clean_looks(raw) -> list:
    """Keep only well-formed outfit looks. A bad piece or look is dropped instead of throwing the whole answer away.
    The caps (3 looks, 6 pieces) are applied AFTER filtering, so a broken entry can never push a good one out."""
    looks = []
    for look in (raw if isinstance(raw, list) else []):
        if len(looks) >= MAX_LOOKS:
            break
        if not isinstance(look, dict) or not isinstance(look.get('pieces'), list):
            continue
        pieces = []
        for p in look['pieces']:
            if len(pieces) >= MAX_PIECES:
                break
            item = _text(p.get('item'), 80) if isinstance(p, dict) else ''
            if not item:
                continue
            hex_ = p['hex'] if isinstance(p.get('hex'), str) and HEX_RX.match(p['hex']) else '#999999'
            pieces.append({'slot': _text(p.get('slot'), 24) or 'Piece', 'item': item, 'colour': _text(p.get('colour'), 30) or item, 'hex': hex_})
        if len(pieces) >= 2:                                           # an outfit needs at least two pieces
            looks.append({'title': _text(look.get('title'), 60) or 'Outfit idea', 'pieces': pieces,
                          'why': _text(look.get('why'), 500), 'relation': _text(look.get('relation'), 40)})
    return looks


def parse_llm_reply(raw: str) -> dict:
    """Validate what the AI returned.

    Current format : {"reply": "...", "looks": [...], "suggestions": [...], "focus": "..."}  (lenient: bad extras are dropped)
    Plain text     : if the model ignored the JSON rule and simply wrote an answer, that text is used as the reply.
    Original format: {"type": "question"|"recommendation", ...} for a single top + partner outfit (still accepted, strict).
    """
    text = re.sub(r'^```(?:json)?|```$', '', raw.strip(), flags=re.M).strip()
    if text and not text.startswith('{'):
        if re.search(r'"(reply|looks|suggestions|focus)"\s*:', text):
            raise ValueError('broken JSON from the AI')                # never show raw JSON in the chat
        return {'reply': text[:MAX_REPLY_CHARS], 'looks': [], 'suggestions': [], 'focus': ''}
    data = json.loads(text, strict=False)                             # tolerate real line breaks in strings
    assert isinstance(data, dict)
    if 'reply' in data:
        reply = _text(data['reply'], MAX_REPLY_CHARS)
        assert reply
        suggestions = [s for s in (_text(x, 60) for x in (data.get('suggestions') if isinstance(data.get('suggestions'), list) else [])) if s]
        return {'reply': reply, 'looks': clean_looks(data.get('looks')), 'suggestions': suggestions[:MAX_SUGGESTIONS], 'focus': _text(data.get('focus'), 40)}
    if data['type'] == 'question':
        assert isinstance(data['text'], str) and data['text']
    else:
        assert data['type'] == 'recommendation'
        for k in ('item', 'color', 'footwear', 'accessories', 'relation', 'why'):
            assert isinstance(data[k], str) and data[k]
        partner = data.get('partner') or data.get('bottom')
        assert isinstance(partner, str) and partner
        kind = data.get('kind', 'top')
        assert kind in engine.PARTNER
        assert [p['label'] for p in data['palette']] == palette_labels(kind) and all(HEX_RX.match(p['hex']) and p['name'] for p in data['palette'])
    return data


def llm_to_reply(data: dict, ctx: engine.Context) -> dict:
    """Convert the AI's JSON into the same dict that engine.process() returns (plus 'looks' and 'focus' for the new format)."""
    if 'reply' in data:
        looks = data['looks']
        return {'type': 'recommendation' if looks else 'info', 'text': data['reply'], 'recommendations': None, 'palette': [],
                'looks': looks, 'suggestions': data['suggestions'] or (LOOK_SUGGESTIONS if looks else []), 'focus': data['focus']}
    if data['type'] == 'question':
        return {'type': 'question', 'text': data['text'], 'recommendations': None, 'palette': [], 'suggestions': []}
    kind = data.get('kind', 'top')
    partner = data.get('partner') or data.get('bottom')
    colour = engine.ALIAS.get(data['color'].lower(), data['color'].lower())
    if colour in engine.C:                                            # keep the offline engine in sync for later fallback
        ctx.set_piece(colour, data['item'], kind)
    return {'type': 'recommendation', 'text': f"For your {data['color']} {data['item']}, try {partner}. {data['why']}",
            'palette': data['palette'], 'suggestions': ['Make it formal', 'What about winter?', 'Show another option'],
            'recommendations': {engine.PARTNER[kind][0]: [partner], 'shoes': [data['footwear']], 'accessories': [data['accessories']],
                                'relation': data['relation'], 'why': data['why']}}
