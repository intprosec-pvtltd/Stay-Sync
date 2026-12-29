"""6039 resident display photos, account-scoped walkthrough and community edits."""
from io import BytesIO

from PIL import Image
from test_v3 import client, req
from test_resident_access_private_chat import owner_account, finish, mobile


def test_resident_profile_photo_persists_and_stays_separate_from_identity(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET', 'qa-6039-only-secret-123456789012345678')
    owner, _ = owner_account()
    resident, phone, h = finish(owner)
    other_owner, _ = owner_account()
    uid = resident['id']
    url = f'/api/identity/display-photos/user/{uid}'
    original_portrait = req('GET', '/identity/portrait/me', h)
    assert original_portrait is not None
    for revision, color in enumerate(('purple', 'orange'), 1):
        image = BytesIO()
        Image.new('RGB', (768, 768), color).save(image, format='PNG')
        result = client.post(url, headers=h, files={'file': ('cropped.png', image.getvalue(), 'image/png')})
        assert result.status_code == 200, result.text
        assert result.json() == {'ok': True, 'revision': revision}
        assert req('GET', '/v3/state', h)['profile']['photo_revision'] == revision
        saved = client.get(url, headers=h)
        assert saved.status_code == 200
        assert saved.headers['content-type'].startswith('image/jpeg')
        assert Image.open(BytesIO(saved.content)).size == (768, 768)
        assert client.get(url, headers=owner).content == saved.content
        assert client.get(url, headers=other_owner).status_code == 404
    # A separately authenticated session gets the same server revision and bytes.
    new_h = {'Authorization': 'Bearer ' + mobile(phone, 'ResidentPass123!')['token']}
    assert req('GET', '/v3/profile', new_h)['photo_revision'] == 2
    assert client.get(url, headers=new_h).content == saved.content
    assert req('GET', '/identity/portrait/me', new_h) == original_portrait
    assert client.delete(url, headers=owner).status_code == 403
    assert client.delete(url, headers=new_h).status_code == 200
    assert req('GET', '/v3/profile', new_h)['photo_revision'] == 0
    assert client.get(url, headers=new_h).status_code == 404
    assert req('GET', '/identity/portrait/me', new_h) == original_portrait


def test_tour_acknowledgement_is_idempotent_and_account_scoped(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET', 'qa-6039-only-secret-123456789012345678')
    owner, _ = owner_account()
    _, phone, h = finish(owner)
    _, _, other = finish(owner)
    assert req('GET', '/v3/state', h)['profile']['home_tour_seen'] is False
    req('POST', '/v3/home-tour/seen', {}, expected=401)
    assert req('POST', '/v3/home-tour/seen', h) == {'seen': True}
    assert req('POST', '/v3/home-tour/seen', h) == {'seen': True}
    req('PATCH', '/v3/profile', h, {'name': 'Updated QA Resident'})
    new_h = {'Authorization': 'Bearer ' + mobile(phone, 'ResidentPass123!')['token']}
    assert req('GET', '/v3/state', new_h)['profile']['home_tour_seen'] is True
    assert req('GET', '/v3/profile', other)['home_tour_seen'] is False
    assert req('GET', '/v3/profile', owner)['home_tour_seen'] is False


def test_community_edit_preserves_reply_and_property_scope(monkeypatch):
    monkeypatch.setenv('PHONE_OTP_SECRET', 'qa-6039-only-secret-123456789012345678')
    owner, _ = owner_account()
    resident, _, h = finish(owner)
    msg = req('POST', '/v3/messages', owner, {'body': 'Original notice', 'property_id': 0}, 201)['id']
    reply = req('POST', '/v3/messages', h, {'body': 'Before editing', 'property_id': 0, 'reply_id': msg}, 201)['id']
    req('PATCH', f'/v3/messages/{reply}', owner, {'body': 'Not mine', 'property_id': 0}, 403)
    req('PATCH', f'/v3/messages/{reply}', h, {'body': 'After editing', 'property_id': 0})
    items = req('GET', '/v3/messages?property_id=0', owner)
    current = next(x for x in items if x['id'] == reply)
    assert current['author_id'] == resident['id'] and current['edited'] is True
    assert current['body'] == 'After editing' and current['reply_id'] == msg
    assert current['reply'] == 'Original notice' and current['property_id'] == 0
