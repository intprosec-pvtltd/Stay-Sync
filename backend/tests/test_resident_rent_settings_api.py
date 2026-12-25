import uuid

from test_v3 import client, login, req, create


def test_resident_rent_settings_api():

    uid = uuid.uuid4().hex
    password = 'LongPassword123!'
    owner_email = f'rent-owner-{uid}@test.pg'
    foreign_email = f'foreign-owner-{uid}@test.pg'
    resident_email = f'rent-resident-{uid}@test.pg'

    def register_owner(email, name, phone):
        response = client.post('/api/v3/register', json={
            'name': name,
            'email': email,
            'phone': phone,
            'password': password,
            'role': 'owner',
            'property_name': 'Rent QA Property'
        })
        response.raise_for_status()
        return login(email, password)

    owner = register_owner(
        owner_email, 'Rent Settings Owner', '9876543210'
    )

    foreign = register_owner(
        foreign_email, 'Foreign Owner', '9876543211'
    )

    property_id = create(
        'property', {'name': 'Rent QA Wing'}, owner
    )

    invitation = req(
        'POST', '/v3/residents/invite', owner, {
            'name': 'Rent QA Resident',
            'email': resident_email,
            'property_id': property_id,
            'monthly_rent': '7500'
        }, 201
    )

    resident_id = invitation['id']

    path = f'/v3/residents/{resident_id}/rent-settings'

    resident_headers = login(
        resident_email,
        invitation['temporary_password']
    )

    def resident_state():
        return next(
            r for r in req('GET', '/v3/state', owner)['residents']
            if r['id'] == resident_id
        )

    before = resident_state()

    initial = req('GET', path, owner)

    assert float(initial['monthly_rent']) == 7500
    assert initial['auto_monthly_rent'] is False

    payload = {
        'monthly_rent': '8500.50',
        'rent_due_day': 10,
        'rent_start_date': '2026-12-25',
        'auto_monthly_rent': True
    }

    saved = req('PUT', path, owner, payload)

    assert float(saved['monthly_rent']) == 8500.50
    assert saved['rent_due_day'] == 10
    assert saved['rent_start_date'] == '2026-12-25'
    assert saved['auto_monthly_rent'] is True
    assert saved['auto_billing_from_period']

    persisted = req('GET', path, owner)

    assert persisted == saved

    after = resident_state()

    for key in ('name', 'email', 'room', 'bed', 'property_id'):
        assert after.get(key) == before.get(key)

    assert float(after['monthly_rent']) == 8500.50
    assert after['rent_due_day'] == 10

    assert client.get(
        '/api' + path, headers=foreign
    ).status_code == 404

    assert client.put(
        '/api' + path, headers=foreign, json=payload
    ).status_code == 404

    assert client.get(
        '/api' + path, headers=resident_headers
    ).status_code == 403

    assert client.put(
        '/api' + path,
        headers=resident_headers,
        json=payload
    ).status_code == 403

    for invalid in (
        {'rent_due_day': 0},
        {'rent_due_day': 32},
        {'monthly_rent': '-100'},
        {'monthly_rent': '0'},
        {'rent_start_date': '2026-02-30'}
    ):
        response = client.put(
            '/api' + path,
            headers=owner,
            json={**payload, **invalid}
        )
        assert response.status_code == 422, response.text

    assert req('GET', path, owner) == saved

    disabled = req('PUT', path, owner, {
        **payload,
        'auto_monthly_rent': False
    })

    assert disabled['auto_monthly_rent'] is False
    assert disabled['auto_billing_from_period'] is None
