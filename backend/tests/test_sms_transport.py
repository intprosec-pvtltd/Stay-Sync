"""2Factor delivery tests. No production key, endpoint calls or real recipients."""
import io,json,sys
from pathlib import Path
from urllib.error import HTTPError,URLError
from urllib.parse import parse_qs
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sms_transport as sms

class Response(io.BytesIO):
    status=200
    def __init__(self,payload):super().__init__(json.dumps(payload).encode())

def send():
    return sms.submit_sms('synthetic-key','INPRSC','12345678901234567','98765432101234567','+919876543210','012345',body='Test OTP 012345')

def test_post_dlt_fields(monkeypatch):
    def fake(req,timeout):
        assert req.full_url=='https://2factor.in/API/R1/'
        assert req.get_method()=='POST' and timeout==15
        assert parse_qs(req.data.decode())=={'module':['TRANS_SMS'],'apikey':['synthetic-key'],'to':['919876543210'],'from':['INPRSC'],'msg':['Test OTP 012345'],'peid':['12345678901234567'],'ctid':['98765432101234567']}
        return Response({'Status':'Success','Details':'provider-request-id'})
    monkeypatch.setattr(sms,'urlopen',fake)
    assert send()=='accepted'

@pytest.mark.parametrize('payload',[{}, {'Status':'Error','Details':'private recipient and OTP'},{'Status':['Success']},['Success']])
def test_rejection_redacted(monkeypatch,payload):
    monkeypatch.setattr(sms,'urlopen',lambda *a,**k:Response(payload))
    with pytest.raises(sms.SmsDeliveryError,match='SMS provider request failed') as err:send()
    assert 'private' not in str(err.value)

def test_failure_redacted(monkeypatch):
    def fake(req,timeout):raise HTTPError(req.full_url,400,'private',{},None)
    monkeypatch.setattr(sms,'urlopen',fake)
    with pytest.raises(sms.SmsDeliveryError) as err:send()
    assert err.value.http_status==400

def test_network_error(monkeypatch):
    def fake(*a,**k):raise URLError('secret')
    monkeypatch.setattr(sms,'urlopen',fake)
    with pytest.raises(sms.SmsDeliveryError) as err:send()
    assert err.value.category=='transport_failure'

def test_requires_exact_dlt_configuration(monkeypatch):
    monkeypatch.setenv('TWOFACTOR_REGISTER_CTID','12345678901234567')
    monkeypatch.setenv('TWOFACTOR_REGISTER_TEXT','OTP {otp} for registration')
    assert sms.template('register','123456')==('12345678901234567','OTP 123456 for registration')
    monkeypatch.delenv('TWOFACTOR_RESET_CTID',raising=False)
    with pytest.raises(sms.SmsDeliveryError):sms.template('reset','123456')
