"""2Factor DLT-approved transactional SMS. No credentials or messages in diagnostics."""
import json
import os
import re
from urllib.parse import urlencode, quote
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

class SmsDeliveryError(Exception):
    def __init__(self, category, http_status=None, provider_code=None):
        super().__init__('SMS provider request failed')
        self.category=category
        self.http_status=http_status
        self.provider_code=provider_code

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def urlopen(request, timeout):
    return build_opener(NoRedirect()).open(request,timeout=timeout)

def configuration():
    key=os.getenv('TWOFACTOR_API_KEY','').strip()
    sender=os.getenv('TWOFACTOR_SENDER_ID','INPRSC').strip()
    peid=os.getenv('TWOFACTOR_PEID','').strip()
    if not key or key.lower().startswith(('replace','example')) or not re.fullmatch(r'[A-Z]{6}',sender) or not re.fullmatch(r'[0-9]{10,25}',peid):
        raise SmsDeliveryError('invalid_configuration')
    return key,sender,peid

def template(purpose,code,body=None):
    if purpose == 'change':
        # Only approved DLT text is ever sent. By default use the existing
        # generic mobile verification template; an explicitly configured
        # change-specific template must have both fields configured.
        if os.getenv('TWOFACTOR_CHANGE_CTID','').strip() or os.getenv('TWOFACTOR_CHANGE_TEXT','').strip():
            purpose = 'change'
        else:
            purpose = 'register'
    if purpose not in ('register','reset','support','enroll','change'):
        raise SmsDeliveryError('missing_template')
    prefix='TWOFACTOR_'+purpose.upper()
    ctid=os.getenv(prefix+'_CTID','').strip()
    text=os.getenv(prefix+'_TEXT','')
    if not re.fullmatch(r'[0-9]{10,25}',ctid):
        raise SmsDeliveryError('missing_template')
    # Only use operator-approved content. Support's historical text requires its own DLT approval.
    if body is not None:
        if purpose!='support' or os.getenv('TWOFACTOR_SUPPORT_BODY_APPROVED')!='1':
            raise SmsDeliveryError('missing_template')
        return ctid,body
    if text.count('{otp}')!=1 or not text.strip():
        raise SmsDeliveryError('missing_template')
    return ctid,text.replace('{otp}',code)

def validate_templates():
    configuration()
    for purpose in ('register','reset','change'):
        template(purpose,'000000')

def submit_sms(api_key,sender,peid,ctid,phone,code,*,body):
    if not re.fullmatch(r'\+91[6-9][0-9]{9}',phone) or not re.fullmatch(r'[0-9]{6}',code):
        raise SmsDeliveryError('invalid_destination')
    otp_templates = {'1077473840027246015': 'SSM_VERIFICATION_OTP', '1077391590000094674': 'SSM_PASSWORD_RESET_V2'}
    template_name = otp_templates.get(ctid)
    if os.getenv('TWOFACTOR_SMS_OTP_V1', '0') == '1' and template_name:
        endpoint = 'https://2factor.in/API/V1/' + '/'.join(
            quote(value, safe='') for value in
            (api_key, 'SMS', phone[3:], code, template_name)
        )
        req = Request(endpoint, headers={'Accept': 'application/json'}, method='GET')
    else:
        req=Request('https://2factor.in/API/R1/',data=urlencode({
            'module':'TRANS_SMS','apikey':api_key,'to':phone[1:],
            'from':sender,'msg':body,'peid':peid,'ctid':ctid
        }).encode(),headers={'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'},method='POST')
    try:
        with urlopen(req,timeout=15) as response:
            raw=response.read(65537)
            if len(raw)>65536:raise SmsDeliveryError('invalid_response')
            status=getattr(response,'status',200)
            if not 200<=status<300:raise SmsDeliveryError('http_rejected',status)
    except HTTPError as exc:
        raise SmsDeliveryError('http_rejected',exc.code) from None
    except (URLError,OSError,TimeoutError):
        raise SmsDeliveryError('transport_failure') from None
    except SmsDeliveryError:raise
    except Exception:raise SmsDeliveryError('unexpected_transport_failure') from None
    try:payload=json.loads(raw)
    except (ValueError,UnicodeError):raise SmsDeliveryError('invalid_response') from None
    if not isinstance(payload,dict) or payload.get('Status')!='Success':
        raise SmsDeliveryError('message_rejected')
    # Provider acceptance is not proof of handset delivery.
    return 'accepted'

def send_code(phone,code,purpose):
    key,sender,peid=configuration()
    ctid,body=template(purpose,code)
    return submit_sms(key,sender,peid,ctid,phone,code,body=body)
