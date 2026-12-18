from types import SimpleNamespace
from guest_invitation import invitation_content


def test_invitation_plain_and_html_escape_and_instructions():
    booking=SimpleNamespace(id='a'*32,name='<Guest>',property_name='PG & Hostel',room_name='R1',arrival='2026-12-16',departure='2026-12-18',guests=1,total=250000,deposit=50000)
    body,html=invitation_content(booking,'Test-Activation-Code','<Approved>')
    assert '\n\nBOOKING DETAILS\n' in body
    assert 'Activation code: Test-Activation-Code' in body
    assert 'First visit' in body and 'Sign in again' in body
    assert 'INR 2500.00' in body and '24 hours' in body
    assert '&lt;Guest&gt;' in html and '&lt;Approved&gt;' in html and 'PG &amp; Hostel' in html
    assert '<Guest>' not in html and '<Approved>' not in html
    assert 'Test-Activation-Code' in html and '<table' in html
