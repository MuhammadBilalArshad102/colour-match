"""Chatbot service: the layer between the API routes and the recommendation engine.

  main.py (routes)  ->  ChatbotService  ->  engine.py (offline rules)
                                        ->  Gemini API  (optional, free tier, only if GEMINI_API_KEY is set)
                                        ->  Claude API  (optional, only if ANTHROPIC_API_KEY is set)

If the AI is not configured, or any AI call fails (rate limit, timeout, bad JSON), the offline engine answers instead,
so the chatbot always replies.

It also stores the conversation of every session in memory (no database needed for the prototype).
"""
import json
import logging
import os
import re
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
LLM_TIMEOUT_S, GEMINI_TIMEOUT_S, MAX_HISTORY = 8.0, 20.0, 8
HEX_RX = re.compile(r'^#[0-9A-Fa-f]{6}$')
LABELS = ['Top', 'Bottom', 'Shoes', 'Extras']


@dataclass
class Session:
    ctx: engine.Context = field(default_factory=engine.Context)   # what the offline engine remembers
    history: list = field(default_factory=list)                    # messages, only used for the AI mode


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
            try:
                reply, mode = self._ask_llm(req.message, session, prefs), 'ai'
            except Exception as exc:                                  # any AI problem -> use the offline engine
                log.warning('AI mode failed (%s); using offline engine', type(exc).__name__)
                mode = 'offline-fallback'
        if reply is None:
            reply = engine.process(req.message, session.ctx, prefs)
        return ChatResponse(session_id=req.session_id, type=reply['type'], response=reply['text'],
                            recommendations=reply['recommendations'], palette=reply['palette'],
                            context=ConversationContext(**session.ctx.summary()), suggestions=reply['suggestions'], mode=mode)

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
        url = GEMINI_URL.format(model=os.environ.get('GEMINI_MODEL', DEFAULT_GEMINI_MODEL))
        body = {
            'systemInstruction': {'parts': [{'text': system}]},
            'contents': [{'role': 'user' if m['role'] == 'user' else 'model', 'parts': [{'text': m['content']}]} for m in msgs],
            'generationConfig': {'responseMimeType': 'application/json', 'maxOutputTokens': 2048, 'temperature': 0.7},
        }
        headers = {'x-goog-api-key': os.environ['GEMINI_API_KEY']}    # key is sent in a header, never put in the URL or logged
        for attempt in (1, 2):                                        # one retry, only for timeouts and server errors
            try:
                r = httpx.post(url, json=body, headers=headers, timeout=GEMINI_TIMEOUT_S)
                if r.status_code >= 500 and attempt == 1:
                    continue
                r.raise_for_status()
                parts = r.json()['candidates'][0]['content']['parts']
                return ''.join(p.get('text', '') for p in parts)
            except httpx.TransportError:
                if attempt == 2:
                    raise
        raise RuntimeError('Gemini call failed')

    @staticmethod
    def _call_claude(system: str, msgs: list) -> str:
        import anthropic                                              # imported here so offline mode never needs it
        client = anthropic.Anthropic(timeout=LLM_TIMEOUT_S, max_retries=0)   # key is read from ANTHROPIC_API_KEY
        for attempt in (1, 2):                                        # one retry
            try:
                return client.messages.create(model=MODEL, max_tokens=600, system=system, messages=msgs).content[0].text
            except anthropic.APIError:
                if attempt == 2:
                    raise
        raise RuntimeError('Claude call failed')


def parse_llm_reply(raw: str) -> dict:
    """Validate the JSON that the AI returns (same rules as the original app.py)."""
    data = json.loads(re.sub(r'^```(?:json)?|```$', '', raw.strip(), flags=re.M).strip())
    if data['type'] == 'question':
        assert isinstance(data['text'], str) and data['text']
    else:
        assert data['type'] == 'recommendation'
        for k in ('item', 'color', 'bottom', 'footwear', 'accessories', 'relation', 'why'):
            assert isinstance(data[k], str) and data[k]
        assert [p['label'] for p in data['palette']] == LABELS and all(HEX_RX.match(p['hex']) and p['name'] for p in data['palette'])
    return data


def llm_to_reply(data: dict, ctx: engine.Context) -> dict:
    """Convert the AI's JSON into the same dict that engine.process() returns."""
    if data['type'] == 'question':
        return {'type': 'question', 'text': data['text'], 'recommendations': None, 'palette': [], 'suggestions': []}
    colour = engine.ALIAS.get(data['color'].lower(), data['color'].lower())
    if colour in engine.C:                                            # keep the offline engine in sync for later fallback
        ctx.set_piece(colour, data['item'], 'top')
    return {'type': 'recommendation', 'text': f"For your {data['color']} {data['item']}, try {data['bottom']}. {data['why']}",
            'palette': data['palette'], 'suggestions': ['Make it formal', 'What about winter?', 'Show another option'],
            'recommendations': {'bottoms': [data['bottom']], 'shoes': [data['footwear']], 'accessories': [data['accessories']],
                                'relation': data['relation'], 'why': data['why']}}