"""API tests: run the real FastAPI app in memory with TestClient."""
import re
from backend.main import app, chatbot, limiter
from backend.schemas import MAX_MESSAGE_LENGTH
from backend.services.chatbot_service import ChatbotService, llm_to_reply, parse_llm_reply

SAMPLE_AI_JSON = ('{"type":"recommendation","item":"shirt","color":"maroon","palette":['
                  '{"label":"Top","name":"maroon","hex":"#7A1F3D"},{"label":"Bottom","name":"beige","hex":"#D8C3A5"},'
                  '{"label":"Shoes","name":"brown","hex":"#7B4B2A"},{"label":"Extras","name":"gold","hex":"#C9A227"}],'
                  '"bottom":"beige chinos","footwear":"brown loafers","accessories":"gold watch","relation":"Warm neutral","why":"Beige softens maroon."}')


# ---------- pages and server ----------
def test_home_page_loads(client):
    r = client.get('/')
    assert r.status_code == 200 and 'text/html' in r.headers['content-type']
    heading = re.search(r'<h1>(.*?)</h1>', r.text)
    assert heading and re.sub(r'<[^>]+>', '', heading[1]) == 'Find Your Perfect Colour Combination'
    assert 'href="/chat"' in r.text
    for section in ('id="home"', 'id="about"', 'id="features"', 'id="contact"', 'id="how"'):
        assert section in r.text


def test_chat_page_loads(client):
    r = client.get('/chat')
    assert r.status_code == 200 and 'id="composer"' in r.text and 'id="newChat"' in r.text and 'href="/"' in r.text


def test_static_files_are_served(client):
    for path in ('/static/css/style.css', '/static/js/chat.js', '/static/js/main.js', '/static/img/logo.svg'):
        assert client.get(path).status_code == 200, path


def test_swagger_docs_work(client):
    assert client.get('/docs').status_code == 200
    spec = client.get('/openapi.json').json()
    assert {'/api/chat', '/api/health', '/api/chat/reset', '/', '/chat'} <= set(spec['paths'])


def test_health(client):
    r = client.get('/api/health')
    assert r.status_code == 200 and r.json()['status'] == 'ok' and r.json()['mode'] == 'offline'


# ---------- chatbot ----------
def test_example_from_the_brief(say):
    d = say('I have a navy blue shirt', 'session_123')
    assert d['success'] is True and d['mode'] == 'offline' and d['type'] == 'recommendation'
    assert set(d['recommendations']) >= {'bottoms', 'shoes', 'accessories', 'relation', 'why'}
    assert len(d['palette']) == 4 and all(re.match(r'^#[0-9A-Fa-f]{6}$', p['hex']) for p in d['palette'])
    assert d['context']['item'] == 'navy shirt' and d['suggestions']
    assert 'tops' not in d['recommendations']            # None fields are left out of the JSON


def test_follow_up_messages_keep_context(say):
    say('maroon shirt')
    d = say('what about black shoes instead?')
    assert d['recommendations']['shoes'] == ['Black sneakers'] and d['context']['item'] == 'maroon shirt'
    d = say('make it formal')
    assert d['context']['occasion'] == 'formal' and d['recommendations']['shoes'] == ['Black leather loafers']


def test_sessions_are_separate(say):
    say('maroon shirt', 'user_a'); say('olive jacket', 'user_b')
    assert say('why does this work?', 'user_a')['context']['item'] == 'maroon shirt'
    assert say('why does this work?', 'user_b')['context']['item'] == 'olive jacket'


def test_dropdown_preferences_are_used(say):
    d = say('navy shirt', occasion='formal', season='winter')
    assert 'tailored trousers' in d['recommendations']['bottoms'][0].lower() and d['context']['season'] == 'winter'


def test_missing_information_gets_a_question(say):
    d = say('I have a nice shirt')
    assert d['type'] == 'question' and 'recommendations' not in d


def test_unrelated_question_is_redirected(say):
    d = say('Who won the cricket match?')
    assert d['type'] == 'info' and 'outfits' in d['response']


def test_new_chat_clears_the_conversation(client, say):
    say('navy shirt', 'reset_me')
    r = client.post('/api/chat/reset', json={'session_id': 'reset_me'})
    assert r.status_code == 200 and r.json()['success'] is True
    assert say('make it formal', 'reset_me')['type'] == 'question'     # the bot forgot the shirt


# ---------- invalid input ----------
def test_empty_and_blank_messages_are_rejected(client):
    for bad in ('', '   ', '\n\t'):
        r = client.post('/api/chat', json={'message': bad, 'session_id': 'x'})
        assert r.status_code == 422 and r.json()['success'] is False and 'type a message' in r.json()['error']


def test_too_long_message_is_rejected(client):
    r = client.post('/api/chat', json={'message': 'a' * (MAX_MESSAGE_LENGTH + 1), 'session_id': 'x'})
    assert r.status_code == 422 and 'too long' in r.json()['error']


def test_missing_or_wrong_body_is_rejected(client):
    assert client.post('/api/chat', json={'session_id': 'x'}).status_code == 422
    assert client.post('/api/chat', content='not json', headers={'Content-Type': 'application/json'}).status_code == 422
    assert client.post('/api/chat', json={'message': 123, 'session_id': 'x'}).status_code == 422
    assert client.post('/api/chat', json=['navy shirt']).status_code == 422


def test_bad_session_id_and_preferences_are_rejected(client):
    assert client.post('/api/chat', json={'message': 'hi', 'session_id': 'bad id!'}).status_code == 422
    r = client.post('/api/chat', json={'message': 'hi', 'session_id': 'x', 'occasion': 'beach'})
    assert r.status_code == 422 and 'occasion' in r.json()['error']


def test_html_in_message_is_returned_as_plain_data(say):
    d = say('<script>alert(1)</script>')
    assert d['type'] == 'info'                            # treated as off-topic text; the page uses textContent so it is never run


def test_wrong_method_and_unknown_url(client):
    assert client.get('/api/chat').status_code == 405
    assert client.get('/nope').status_code in (404,)


def test_rate_limit(client):
    codes = [client.post('/api/chat', json={'message': 'hi', 'session_id': 'x'}).status_code for _ in range(limiter.per_minute + 2)]
    assert codes[:limiter.per_minute] == [200] * limiter.per_minute and codes[-1] == 429


def test_unexpected_server_error_returns_clean_json(monkeypatch):
    from fastapi.testclient import TestClient
    monkeypatch.setattr(chatbot, 'handle', lambda req: 1 / 0)
    r = TestClient(app, raise_server_exceptions=False).post('/api/chat', json={'message': 'hi', 'session_id': 'x'})
    assert r.status_code == 500 and r.json()['success'] is False and 'Traceback' not in r.text


# ---------- optional AI mode ----------
def test_ai_mode_failure_falls_back_to_offline(client, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fake-key')
    monkeypatch.setattr(ChatbotService, '_ask_llm', lambda *a, **k: (_ for _ in ()).throw(RuntimeError('API down')))
    d = client.post('/api/chat', json={'message': 'navy shirt', 'session_id': 'fb'}).json()
    assert d['mode'] == 'offline-fallback' and d['type'] == 'recommendation'


def test_ai_mode_reply_is_converted(client, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'fake-key')
    monkeypatch.setattr(ChatbotService, '_ask_llm', lambda self, msg, session, prefs: llm_to_reply(parse_llm_reply(SAMPLE_AI_JSON), session.ctx))
    d = client.post('/api/chat', json={'message': 'maroon shirt', 'session_id': 'ai'}).json()
    assert d['mode'] == 'ai' and d['recommendations']['bottoms'] == ['beige chinos'] and len(d['palette']) == 4
    assert client.get('/api/health').json()['mode'] == 'ai'
