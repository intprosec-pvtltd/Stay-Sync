"""Direct UPI checkout primitives. No payment-provider calls or trust in client callbacks."""
import os, re, io, base64, csv, json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler
from fastapi import HTTPException
from pydantic import BaseModel, Field

IST=timezone(timedelta(hours=5,minutes=30))
DEFAULT_SLABS=[{'max':30,'rate':4900},{'max':60,'rate':2900},{'max':120,'rate':2600},{'max':None,'rate':2300}]
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class BillingProfile(BaseModel):
    name:str=Field(min_length=2,max_length=160)
    address:str=Field(min_length=5,max_length=500)
    state:str=Field(pattern=r'^(0[1-9]|[12][0-9]|3[0-8])$')
    gstin:str=Field(default='',max_length=15)

class UPIConfig(BaseModel):
    upi_id:str=Field(max_length=120)
    payee:str=Field(max_length=120)
    enabled:bool=False

class TaxConfig(BaseModel):
    enabled:bool=False
    gstin:str=Field(default='',max_length=15)
    name:str=Field(default='IntProSec Private Limited',max_length=160)
    address:str=Field(default='',max_length=500)
    state:str=Field(default='',max_length=2)
    sac:str=Field(default='',max_length=6)
    rate_bps:int=Field(default=1800,ge=0,le=10000)
    inclusive:bool=False

class SlabConfig(BaseModel):
    rates:list[int]=Field(min_length=4,max_length=4)

def valid_gstin(gstin,state):
    if not re.fullmatch(r'[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]',gstin) or gstin[:2]!=state:return False
    chars='0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';total=0
    for i,c in enumerate(gstin[:-1]):
        v=chars.index(c)*(1 if i%2==0 else 2);total+=v//36+v%36
    return chars[(36-total%36)%36]==gstin[-1]

def profile_values(body):
    d=body.model_dump();d={k:v.strip() for k,v in d.items()};d['gstin']=d['gstin'].upper()
    if len(d['name'])<2 or len(d['address'])<5:raise HTTPException(422,'Enter legal billing name and address')
    if d['gstin'] and not valid_gstin(d['gstin'],d['state']):raise HTTPException(422,'GSTIN format, state or checksum is invalid')
    return d

def tax_values(body):
    d=body.model_dump();d['gstin']=d['gstin'].strip().upper();d['name']=d['name'].strip();d['address']=d['address'].strip()
    if d['enabled'] and (not valid_gstin(d['gstin'],d['state']) or not d['name'] or not d['address'] or not re.fullmatch(r'\d{6}',d['sac'])):
        raise HTTPException(422,'Valid supplier GSTIN, state, legal address and six-digit SAC required before GST is enabled')
    return d

def upi_values(body):
    d=body.model_dump();d['upi_id']=d['upi_id'].strip();d['payee']=d['payee'].strip()
    if d['enabled'] and (not re.fullmatch(r'[A-Za-z0-9._-]{2,100}@[A-Za-z0-9.-]{2,40}',d['upi_id']) or not d['payee']):raise HTTPException(422,'Valid merchant UPI ID and payee required')
    return d

def tax_breakdown(amount,tax,profile=None):
    """Input and result are paise. Round each intra-state component separately."""
    if not isinstance(amount,int) or amount<0:raise ValueError('Invalid amount')
    enabled=bool(tax.get('enabled'));rate=int(tax.get('rate_bps',1800)) if enabled else 0
    if enabled and not profile:raise HTTPException(409,'Save your billing profile before creating a GST invoice')
    if enabled and not valid_gstin(tax.get('gstin',''),tax.get('state','')):raise HTTPException(503,'Supplier GST registration is not configured')
    base=(amount*10000+(10000+rate)//2)//(10000+rate) if enabled and tax.get('inclusive') else amount
    if enabled and profile['state']==tax['state']:
        cgst=(base*rate+10000)//20000;sgst=cgst;igst=0
    else:cgst=sgst=0;igst=(base*rate+5000)//10000
    # Inclusive rounding residual assigned to SGST or IGST, preserving advertised gross.
    if enabled and tax.get('inclusive'):
        residual=amount-base-cgst-sgst-igst
        if profile['state']==tax['state']:sgst+=residual
        else:igst+=residual
    return {'subtotal_cents':base,'gst_basis_points':rate,'cgst_cents':cgst,'sgst_cents':sgst,'igst_cents':igst,'gst_cents':cgst+sgst+igst,'amount_cents':base+cgst+sgst+igst,'supplier':dict(tax),'customer':dict(profile or {}),'tax_enabled':enabled,'inclusive':bool(tax.get('inclusive'))}

def resident_rate(n,slabs=DEFAULT_SLABS,custom=None):
    if n<0:raise ValueError('Invalid resident count')
    if n==0:return 0
    for s in slabs:
        if s['max'] is None or n<=s['max']:return s['rate']
    return custom

def payment_uri(config,reference,amount,description):
    if not config or not config.get('enabled'):raise HTTPException(503,'Corporate UPI payments are not enabled')
    cfg=upi_values(UPIConfig(**config))
    if not isinstance(amount,int) or amount<=0:raise HTTPException(422,'No positive payable amount')
    return 'upi://pay?'+urlencode({'pa':cfg['upi_id'],'pn':cfg['payee'],'tr':reference,'tn':description,'am':f'{amount//100}.{amount%100:02d}','cu':'INR'})

def qr_data(uri):
    import qrcode
    from qrcode.image.pil import PilImage
    buf=io.BytesIO();qrcode.make(uri,image_factory=PilImage,box_size=7,border=4).save(buf,format='PNG')
    return 'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()

def account_preview(config):
    """Amount-free account QR for authenticated settings; never a payment order."""
    result=dict(config or {})
    if result.get('enabled'):
        cfg=upi_values(UPIConfig(**result))
        result['account_qr']=qr_data('upi://pay?'+urlencode({'pa':cfg['upi_id'],'pn':cfg['payee'],'cu':'INR'}))
    return result

def checkout(config,reference,amount,description):
    uri=payment_uri(config,reference,amount,description)
    return {'reference':reference,'amount_cents':amount,'upi_uri':uri,'qr_data':qr_data(uri),'payee':config['payee'],'upi_id':config['upi_id']}

def fy(when=None):
    d=when or datetime.now(IST);y=d.year if d.month>=4 else d.year-1
    return f'{y%100:02d}{(y+1)%100:02d}'

def pdf_document(number,date,description,details,status):
    """Historical immutable snapshot; a paid receipt is not a new tax invoice."""
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from xml.sax.saxutils import escape
    b=io.BytesIO();styles=getSampleStyleSheet();supplier=details.get('supplier',{});customer=details.get('customer',{})
    heading='Tax invoice' if details.get('tax_enabled') else 'Invoice (GST not charged)'
    story=[Paragraph(heading,styles['Title']),Paragraph(escape(str(number)),styles['Heading2']),Paragraph('Date: '+escape(str(date)[:10])+' | Payment status: '+escape(status),styles['Normal']),Spacer(1,14)]
    for title,party in [('Supplier',supplier),('Bill to',customer)]:
        story.append(Paragraph(title,styles['Heading3']))
        for key in ('name','address','gstin','state'):
            if party.get(key):story.append(Paragraph(escape(key.upper()+': '+str(party[key])),styles['Normal']))
    story.extend([Spacer(1,10),Paragraph(escape(description),styles['Heading3']),Paragraph('SAC: '+escape(supplier.get('sac') or 'Not configured')+' | GST rate: '+f"{details.get('gst_basis_points',0)/100:g}%"+' | Place of supply: '+escape(customer.get('state') or 'Not recorded'),styles['Normal'])])
    rows=[['Description','INR']]
    # Only use actual stored line items. Older and non-subscription documents
    # retain their historical format, without inventing absent charges.
    if all(isinstance(details.get(k),int) for k in ('owner_charge_cents','resident_charge_cents','owner_rate_cents','resident_rate_cents')):
        term=details.get('months',1)
        rows.extend([
            [f"Owners ({details['owners']} x {details['owner_rate_cents']/100:,.2f} x {term} mo.)",f"{details['owner_charge_cents']/100:,.2f}"],
            [f"Residents ({details['residents']} x {details['resident_rate_cents']/100:,.2f} x {term} mo.)",f"{details['resident_charge_cents']/100:,.2f}"],
        ])
        if details.get('discount_cents',0)>0:
            rows.append(['Approved discount',f"-{details['discount_cents']/100:,.2f}"])
    rows.extend([[label,f'{details.get(k,0)/100:,.2f}'] for label,k in [('Taxable/base value','subtotal_cents'),('CGST','cgst_cents'),('SGST','sgst_cents'),('IGST','igst_cents'),('Total','amount_cents')]])
    table=Table(rows,colWidths=[280,150]);table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#38204e')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('ALIGN',(1,1),(-1,-1),'RIGHT'),('BOTTOMPADDING',(0,0),(-1,-1),8),('LINEABOVE',(0,-1),(-1,-1),1,colors.grey)]));story.extend([Spacer(1,10),table,Spacer(1,12),Paragraph('Reverse charge: No (subject to confirmed service classification). Computer generated record; statutory signing/e-invoicing requirements must be handled where applicable.',styles['Normal'])]);SimpleDocTemplate(b,title=heading).build(story)
    return {'filename':str(number)+'.pdf','data':base64.b64encode(b.getvalue()).decode(),'media_type':'application/pdf'}

def csv_report(rows):
    fields=['invoice_number','date','customer_gstin','place_of_supply','subtotal_cents','gst_basis_points','cgst_cents','sgst_cents','igst_cents','gst_cents','amount_cents','status','owners','residents','months','owner_rate_cents','resident_rate_cents','owner_charge_cents','resident_charge_cents','gross_cents','discount_cents']
    out=io.StringIO();w=csv.DictWriter(out,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    return {'filename':'gst-report.csv','data':base64.b64encode(out.getvalue().encode()).decode(),'media_type':'text/csv'}

class StatementInput(BaseModel):
    csv_text:str=Field(min_length=1,max_length=1000000)

def reconcile_statement(text,payments):
    """Review aid only. An uploaded file is not a bank authentication mechanism."""
    reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff')))
    if not reader.fieldnames or not {'reference','amount_paise'}.issubset(reader.fieldnames):raise HTTPException(422,'CSV must contain reference,amount_paise columns')
    expected={}
    for p in payments:expected.setdefault(str(p['reference']).strip().upper(),[]).append(p)
    seen={};rows=[]
    for i,row in enumerate(reader):
        if i>=10000:raise HTTPException(422,'Maximum 10000 bank rows')
        ref=str(row.get('reference') or '').strip().upper();amount=str(row.get('amount_paise') or '').strip()
        if not re.fullmatch(r'[A-Z0-9_/-]{6,100}',ref) or not amount.isdigit() or len(amount)>14:raise HTTPException(422,f'Invalid bank row {i+2}')
        n=int(amount);matches=expected.get(ref,[]);seen[ref]=seen.get(ref,0)+1
        rows.append({'reference':ref,'amount_paise':n,'matches':matches,'result':'match' if len(matches)==1 and matches[0]['amount_paise']==n else 'amount_mismatch' if len(matches)==1 else 'ambiguous' if matches else 'unmatched'})
    for row in rows:
        if seen[row['reference']]>1:row['result']='duplicate_bank_reference'
    return {'rows':rows,'matched':sum(r['result']=='match' for r in rows),'total':len(rows),'note':'Compare to authenticated bank records; this does not approve payments.'}
