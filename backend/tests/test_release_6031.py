"""Conversational AI regression checks using a synthetic model and local QA DB."""
import json
import uuid
from types import SimpleNamespace

from fastapi.testclient import TestClient
from main import app, SessionLocal, Tenant, User, passwords
import copilot

PW = 'QaTestPassword123!'
BASE = '/api/v3/copilot'


def account(c, role):
    email = uuid.uuid4().hex+'@example.test'
    with SessionLocal.begin() as s:
        t = Tenant(name='PRIVATE QA tenant label')
        s.add(t)
        s.flush()
        s.add(User(tenant_id=t.id, name='PRIVATE QA identity', email=email,
                   role=role, password_hash=passwords.hash(PW), room=''))
    r = c.post('/api/login', json={'email': email, 'password': PW})
    assert r.status_code == 200, r.text
    return {'Authorization': 'Bearer '+r.json()['token']}


def ask(c, headers, question, conversation=None):
    body = {'question': question}
    if conversation:
        body['conversation'] = conversation
    r = c.post(BASE+'/ask', headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_model_conversation_and_account_bound_context(monkeypatch):
    monkeypatch.setenv('ALLOW_LEGACY_EMAIL_LOGIN', 'true')
    monkeypatch.setenv('COPILOT_LLM_URL', 'https://model.example.test/v1/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL', 'test-conversational-model')
    monkeypatch.setenv('COPILOT_LLM_KEY', 'synthetic-qa-provider-secret')
    calls = []
    class Response:
        def __init__(self, answer):
            self.answer = answer
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, *args):
            return json.dumps({'choices': [{'message': {'content': self.answer}}]}).encode()
    def fake(request, **kwargs):
        assert request.get_header('Authorization') == 'Bearer synthetic-qa-provider-secret'
        calls.append(json.loads(request.data))
        return Response('Open My rent & receipts.' if len(calls) == 1 else 'Next, select the invoice you want to review.')
    monkeypatch.setattr(copilot, 'urlopen', fake)
    c = TestClient(app)
    resident = account(c, 'resident')
    other = account(c, 'resident')
    owner = account(c, 'owner')
    assert c.get(BASE+'/status').status_code == 401
    assert c.get(BASE+'/status', headers=resident).json()['model_configured'] is True

    first = ask(c, resident, 'How can I pay my rent?')
    assert first['mode'] == 'rag' and first['availability'] == 'ready'
    assert any(x['route'] == 'rent' for x in first['sources'])
    assert first['conversation']
    second = ask(c, resident, 'What do I do next?', first['conversation'])
    assert second['mode'] == 'rag'
    assert any(x['route'] == 'rent' for x in second['sources'])
    assert calls[1]['messages'][-3:] == [
        {'role': 'user', 'content': 'How can I pay my rent?'},
        {'role': 'assistant', 'content': 'Open My rent & receipts.'},
        {'role': 'user', 'content': 'What do I do next?'},
    ]
    assert 'PRIVATE QA' not in json.dumps(calls)

    # Other accounts cannot replay a signed conversation even with the same role.
    cross = ask(c, other, 'Hello', first['conversation'])
    assert cross['context_reset']
    assert len(calls[-1]['messages']) == 2
    assert all('Open My rent' not in m['content'] for m in calls[-1]['messages'])
    cross_role = ask(c, owner, 'Hello', first['conversation'])
    assert cross_role['context_reset']
    assert len(calls[-1]['messages']) == 2

    # Personal identifiers are not sent to the external model or returned in a
    # context token. Existing context remains intact for future safe questions.
    before = len(calls)
    private = ask(c, resident, 'Rent for person@example.test', second['conversation'])
    assert private['availability'] == 'private' and len(calls) == before
    assert 'person@example.test' not in json.dumps(private)
    assert private['sources'] == []
    next_turn = ask(c, resident, 'Explain the next step.', private['conversation'])
    assert len(calls) == before + 1 and next_turn['mode'] == 'rag'
    assert 'person@example.test' not in json.dumps(calls[-1])
    assert all(x['route'] not in ('dues', 'shortStay') for x in next_turn['sources'])


def test_offline_status_and_contextual_guide(monkeypatch):
    monkeypatch.setenv('ALLOW_LEGACY_EMAIL_LOGIN', 'true')
    monkeypatch.setenv('COPILOT_LLM_URL', '')
    monkeypatch.setenv('COPILOT_LLM_MODEL', '')
    c = TestClient(app)
    resident = account(c, 'resident')
    assert c.get(BASE+'/status', headers=resident).json()['model_configured'] is False
    result = ask(c, resident, 'How can I pay rent?')
    assert result['availability'] == 'not_configured'
    assert result['mode'] == 'knowledge'
    follow = ask(c, resident, 'What do I do next?', result['conversation'])
    assert any(x['route'] == 'rent' for x in follow['sources'])
    monkeypatch.setenv('COPILOT_LLM_URL', 'https://model.example.test/v1/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL', 'test')
    monkeypatch.setattr(copilot, 'urlopen', lambda *a, **k: (_ for _ in ()).throw(OSError('offline')))
    assert ask(c, resident, 'Rent')['availability'] == 'unavailable'


def test_context_tampering_size_and_endpoint_validation(monkeypatch):
    user = SimpleNamespace(id=5, tenant_id=6, role='resident')
    other = SimpleNamespace(id=7, tenant_id=6, role='resident')
    turns = [{'question': 'வணக்கம்' * 40, 'answer': 'வணக்கம்' * 240, 'routes': ['rent', 'shortStay']}] * 4
    token = copilot.save_context(user, turns)
    assert len(token) <= 30000
    history = copilot.load_context(token, user)
    assert history and len(history) <= 4
    assert history[-1]['routes'] == ['rent']
    assert copilot.load_context(token, other) == []
    parts = token.split('.')
    parts[2] = ('B' if parts[2][0] == 'A' else 'A') + parts[2][1:]
    assert copilot.load_context('.'.join(parts), user) == []
    monkeypatch.setenv('COPILOT_LLM_MODEL', 'test')
    for endpoint in ['http://external.example.test/api', 'file:///tmp/test', 'https://user:pass@example.test/model']:
        monkeypatch.setenv('COPILOT_LLM_URL', endpoint)
        assert copilot.model_config() is None
    monkeypatch.setenv('COPILOT_LLM_URL', 'http://127.0.0.1:11434/v1/chat/completions')
    assert copilot.model_config() is not None


def test_simulator_is_qa_only_and_labeled(monkeypatch):
    monkeypatch.setenv('COPILOT_LLM_URL', 'http://127.0.0.1:8011/v1/chat/completions')
    monkeypatch.setenv('COPILOT_LLM_MODEL', copilot.QA_MODEL)
    monkeypatch.setenv('COPILOT_LLM_KEY', 'staysync-qa-local-only')
    monkeypatch.setenv('COPILOT_LLM_MODE', 'qa_simulated')
    monkeypatch.setenv('STAYSYNC_QA_ONLY', '1')
    monkeypatch.setenv('STAYSYNC_ENV', 'production')
    assert copilot.model_config() is None
    monkeypatch.setenv('STAYSYNC_ENV', 'development')
    monkeypatch.setenv('STAYSYNC_QA_ONLY', '0')
    assert copilot.model_config() is None
    monkeypatch.setenv('STAYSYNC_QA_ONLY', '1')
    assert copilot.model_config() is not None
    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self, *args):
            return json.dumps({'choices': [{'message': {'content': 'This is a simulated QA response.'}}]}).encode()
    monkeypatch.setattr(copilot, 'urlopen', lambda *a, **k: Response())
    result = copilot.grounded_answer('Hello', 'resident')
    assert result['mode'] == result['availability'] == 'simulated'
