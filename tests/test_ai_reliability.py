import pytest

from backend.services.chatbot_service import ChatbotService, parse_llm_reply


def test_broken_json_is_never_shown_as_text():
    with pytest.raises(ValueError):
        parse_llm_reply('Some answer", "looks": [], "focus": "pink lehenga"}')


def test_ai_failure_does_not_invent_an_unrelated_outfit(monkeypatch, say):
    say('brown skirt')
    monkeypatch.setenv('GEMINI_API_KEY', 'test')

    def fail(system, msgs):
        raise RuntimeError('HTTP 429')

    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(fail))
    data = say('Next week is my brother walima, what should I wear?')
    assert data['mode'] == 'offline-fallback'
    assert data['palette'] == [] and 'try' not in data['response'].lower().split()[:5]


def test_rate_limit_moves_to_backup_model(monkeypatch):
    import httpx
    calls = []

    def post(url, **kw):
        calls.append(url)
        if len(calls) < 3:
            return httpx.Response(429, text='quota', request=httpx.Request('POST', url))
        body = {'candidates': [{'content': {'parts': [{'text': '{"reply":"ok"}'}]}, 'finishReason': 'STOP'}]}
        return httpx.Response(200, json=body, request=httpx.Request('POST', url))

    monkeypatch.setenv('GEMINI_API_KEY', 'test')
    monkeypatch.delenv('GEMINI_MODEL', raising=False)
    monkeypatch.setattr(httpx, 'post', post)
    monkeypatch.setattr('time.sleep', lambda s: None)
    assert ChatbotService._call_gemini('s', [{'role': 'user', 'content': 'hi'}]) == '{"reply":"ok"}'
    assert 'gemini-3.1-flash-lite' in calls[-1]


def test_ai_receives_the_whole_chat_when_garments_change(monkeypatch, say):
    seen = []

    def fake(system, msgs):
        seen.append([m['content'] for m in msgs if m['role'] == 'user'])
        return '{"reply":"ok","looks":[],"suggestions":[],"focus":""}'

    monkeypatch.setenv('GEMINI_API_KEY', 'test')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(fake))
    asked = ['style my pink lehenga', 'now a coat', 'and a skirt', 'go back to the lehenga']
    for message in asked:
        assert say(message)['mode'] == 'ai'
    assert seen[-1] == asked


def _fail(system, msgs):
    raise RuntimeError('HTTP 429')


def test_follow_up_is_answered_by_rules_after_an_ai_reply(monkeypatch, say):
    monkeypatch.setenv('GEMINI_API_KEY', 'test')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(lambda s, m: '{"reply":"ok"}'))
    say('I have brown skirt how to style it')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(_fail))
    data = say('What about winter?')
    assert data['type'] == 'recommendation' and 'brown skirt' in data['response']


def test_husband_question_and_its_follow_up_use_rules(monkeypatch, say):
    monkeypatch.setenv('GEMINI_API_KEY', 'test')
    monkeypatch.setattr(ChatbotService, '_call_gemini', staticmethod(_fail))
    for message in ('i am wearing pink saree what my husband should wear to match me', 'What about winter?'):
        text = say(message)['response']
        assert 'your husband can wear' in text and 'AI' not in text
