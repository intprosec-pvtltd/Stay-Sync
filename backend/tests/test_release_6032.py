"""Build 6032: live-provider payload, saved history, TTL and ownership."""
import json
import time
from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient
from main import app, SessionLocal
from test_release_6031 import account
import copilot

BASE = '/api/v3/copilot'


def request(c, headers, question, thread_id=None):
    data = {'question': question, 'save_history': True, 'time_zone_offset_minutes': 330}
    if thread_id:
        data['thread_id'] = thread_id
    return c.post(BASE+'/ask', headers=headers, json=data)


def fake_responses(monkeypatch):
    monkeypatch.setenv('ALLOW_LEGACY_EMAIL_LOGIN', 'true')
    monkeypatch.setenv('COPILOT_LLM_MODE', 'live')
    monkeypatch.setenv('COPILOT_LLM_MODEL', 'gpt-6-luna')
    monkeypatch.setenv('COPILOT_LLM_URL', 'https://api.openai.com/v1/responses')
    monkeypatch.setenv('COPILOT_LLM_KEY', 'synthetic-qa-key')
    calls = []
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, *args):
            return json.dumps({'output': [{'type': 'message', 'content': [
                {'type': 'output_text', 'text': 'I can help. Open My rent and choose the invoice.'}]}]}).encode()
    def fake(req, **kwargs):
        assert req.get_header('Authorization') == 'Bearer synthetic-qa-key'
        assert req.full_url == 'https://api.openai.com/v1/responses'
        payload = json.loads(req.data)
        assert payload['model'] == 'gpt-6-luna'
        assert payload['store'] is False
        assert payload['reasoning'] == {'effort': 'none'}
        assert 'temperature' not in payload
        calls.append(payload)
        return Response()
    monkeypatch.setattr(copilot, 'urlopen', fake)
    return calls


def test_conversation_persists_between_sessions_and_is_private(monkeypatch):
    calls = fake_responses(monkeypatch)
    c = TestClient(app)
    a = account(c, 'resident')
    b = account(c, 'resident')
    assert c.get(BASE+'/threads').status_code == 401
    first = request(c, a, 'How do I pay rent?')
    assert first.status_code == 200, first.text
    result = first.json()
    assert result['mode'] == 'rag' and result['availability'] == 'ready'
    tid = result['thread_id']
    expires = result['expires_at']
    assert 7*86400-5 < expires-time.time() <= 7*86400
    # New client, no signed conversation token, same account.
    second = request(TestClient(app), a, 'What next?', tid)
    assert second.status_code == 200, second.text
    assert second.json()['expires_at'] == expires
    assert calls[-1]['input'][-3]['content'] == 'How do I pay rent?'
    assert calls[-1]['input'][-1]['content'] == 'What next?'
    assert 'PRIVATE QA identity' not in json.dumps(calls)
    rows = c.get(BASE+'/threads', headers=a).json()
    assert len(rows) == 1 and rows[0]['id'] == tid
    assert rows[0]['expires_at'] == expires
    detail = c.get(BASE+'/threads/'+tid, headers=a).json()
    assert [v['question'] for v in detail['turns']] == ['How do I pay rent?', 'What next?']
    assert c.get(BASE+'/threads', headers=b).json() == []
    assert c.get(BASE+'/threads/'+tid, headers=b).status_code == 404
    assert c.delete(BASE+'/threads/'+tid, headers=b).status_code == 404
    assert request(c, b, 'Hello', tid).status_code == 404
    before = len(calls)
    assert request(c, a, 'Rent for person@example.test', tid).json()['availability'] == 'private'
    assert len(calls) == before
    assert len(c.get(BASE+'/threads/'+tid, headers=a).json()['turns']) == 2
    new = request(c, a, 'Hello').json()
    assert new['thread_id'] != tid
    assert len(calls[-1]['input']) == 2
    assert c.delete(BASE+'/threads/'+tid, headers=a).json()['deleted'] is True
    assert c.get(BASE+'/threads/'+tid, headers=a).status_code == 404
    assert len(c.get(BASE+'/threads', headers=a).json()) == 1


def test_expiry_is_enforced_and_purged(monkeypatch):
    fake_responses(monkeypatch)
    c = TestClient(app)
    a = account(c, 'resident')
    old = request(c, a, 'Hello').json()['thread_id']
    fresh = request(c, a, 'Rent').json()['thread_id']
    with SessionLocal.begin() as s:
        s.get(copilot.CopilotThread, old).expires_at = time.time()-1
    assert c.get(BASE+'/threads/'+old, headers=a).status_code == 404
    with SessionLocal() as s:
        assert copilot.purge_expired(s) >= 1
        assert s.get(copilot.CopilotThread, old) is None
        assert s.get(copilot.CopilotThread, fresh) is not None
    assert request(c, a, 'What next?', old).status_code == 404
    assert [v['id'] for v in c.get(BASE+'/threads', headers=a).json()] == [fresh]


def test_calendar_and_privacy_without_model(monkeypatch):
    monkeypatch.setenv('COPILOT_LLM_URL', '')
    monkeypatch.setenv('COPILOT_LLM_MODEL', '')
    monkeypatch.setattr(copilot, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(AssertionError('unexpected provider call')))
    now = datetime.now(timezone.utc).astimezone(timezone(timedelta(minutes=330)))
    result = copilot.grounded_answer('today day', 'owner', offset_minutes=330)
    assert result['mode'] == 'local'
    assert now.strftime('%A, %d %B %Y') in result['answer']
    assert result['sources'] == []
    assert copilot.retrieve('today day', 'owner') == []
    assert copilot.grounded_answer('How can I collect rent?', 'owner')['sources']
    assert copilot.grounded_answer('My OTP is 123456', 'owner')['availability'] == 'private'
    monkeypatch.setenv('COPILOT_LLM_URL', 'https://api.openai.com/v1/responses')
    monkeypatch.setenv('COPILOT_LLM_MODEL', 'gpt-6-luna')
    monkeypatch.setenv('COPILOT_LLM_KEY', '')
    assert copilot.model_config() is None


def test_deleted_thread_cannot_reappear_after_model_wait(monkeypatch):
    fake_responses(monkeypatch)
    c = TestClient(app)
    a = account(c, 'resident')
    tid = request(c, a, 'Rent').json()['thread_id']
    original = copilot.grounded_answer
    def concurrent_delete(*args, **kwargs):
        result = original(*args, **kwargs)
        with SessionLocal.begin() as s:
            s.delete(s.get(copilot.CopilotThread, tid))
        return result
    monkeypatch.setattr(copilot, 'grounded_answer', concurrent_delete)
    assert request(c, a, 'What next?', tid).status_code == 409
    assert c.get(BASE+'/threads/'+tid, headers=a).status_code == 404
