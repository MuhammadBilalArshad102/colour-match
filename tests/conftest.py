import pytest
from fastapi.testclient import TestClient
from backend.main import app, chatbot, limiter


@pytest.fixture(autouse=True)
def offline_and_fresh(monkeypatch):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)    # tests must work WITHOUT an API key
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)       # .env is now auto-loaded, so also keep Gemini out of the tests
    limiter.hits.clear()
    chatbot.store._data.clear()                               # every test starts with no sessions


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def say(client):
    """say('message', sid='a') -> parsed JSON of POST /api/chat"""
    def _say(message, sid='test_session', **extra):
        r = client.post('/api/chat', json={'message': message, 'session_id': sid, **extra})
        assert r.status_code == 200, r.text
        return r.json()
    return _say
