"""Stay Sync Manage — owner subscription billing and manual QR payment workflow.

Integration is deliberately fail-closed: create_router requires the existing
project's authenticated-principal resolver and resident/bed count adapter.
Never mount this router with demo or anonymous dependencies.
"""
from __future__ import annotations

import io
import logging
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Callable

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, Header
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import MetaData, Table, Column, Integer, String, LargeBinary, Text, select, update

import direct_upi as direct

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_QR_BYTES = 2 * 1024 * 1024
FIXED_OWNER_RATE_CENTS = 2900
# Release 6042: one volume rate for every billable resident in an organization.
# Above 250 no new price was supplied; continue the previous ₹29 rate.
RESIDENT_SLABS = tuple((slab['max'],slab['rate']) for slab in direct.DEFAULT_SLABS)
LEGACY_LARGE_RESIDENT_RATE_CENTS = 2900
PRICING_POLICY = 'resident_volume_6042'

def resident_volume_rate(residents:int)->int:
    if not isinstance(residents,int) or isinstance(residents,bool) or residents<0:
        raise ValueError('Invalid billable resident count')
    if residents==0:return 0
    return next((rate for maximum,rate in RESIDENT_SLABS if residents<=maximum),
                LEGACY_LARGE_RESIDENT_RATE_CENTS)
GST_BASIS_POINTS = 1800

def calculate_invoice(residents: int, owners: int=0, gst_basis_points: int=GST_BASIS_POINTS) -> dict:
    """Volume rate per resident, unchanged owner rate, paise only."""
    if not all(type(n) is int and n>=0 for n in (residents,owners)):
        raise ValueError('Invalid billable count')
    count=residents+owners
    owner_charge=owners*FIXED_OWNER_RATE_CENTS
    resident_rate=resident_volume_rate(residents)
    resident_charge=residents*resident_rate
    subtotal=owner_charge+resident_charge
    gst=(subtotal*gst_basis_points+5000)//10000
    return {'residents':residents,'owners':owners,'billable_users':count,
            'owner_rate_cents':FIXED_OWNER_RATE_CENTS,'resident_rate_cents':resident_rate,
            'owner_charge_cents':owner_charge,'resident_charge_cents':resident_charge,
            'gross_cents':subtotal,'discount_cents':0,'months':1,'custom_required':False,
            'pricing_policy':PRICING_POLICY,
            'subtotal_cents':subtotal,'gst_basis_points':gst_basis_points,
            'gst_cents':gst,'amount_cents':subtotal+gst}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def cents(value: object) -> int:
    d = Decimal(str(value))
    if not d.is_finite() or d < 0 or d > Decimal('1000000'):
        raise ValueError('Invalid rate')
    return int((d * 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def rupees(value: int) -> str:
    return f'{Decimal(value)/100:.2f}'


def detected_image(data: bytes) -> str | None:
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data[:3] == b'\xff\xd8\xff' and data.endswith(b'\xff\xd9'):
        return 'image/jpeg'
    return None


class BillingStore:
    def __init__(self, db_path: str, media_dir: str):
        self.db_path = str(Path(db_path).resolve())
        self.media_dir = Path(media_dir).resolve()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.qr_table = None
        self.qr_engine = None
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS ss_pricing (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    bed_rate_cents INTEGER NOT NULL, resident_rate_cents INTEGER NOT NULL,
                    updated_at TEXT NOT NULL, updated_by TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ss_qr (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    filename TEXT NOT NULL, media_type TEXT NOT NULL,
                    beneficiary TEXT NOT NULL, upi_id TEXT NOT NULL,
                    enabled INTEGER NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ss_invoices (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, period TEXT NOT NULL,
                    beds INTEGER NOT NULL, residents INTEGER NOT NULL,
                    bed_rate_cents INTEGER NOT NULL, resident_rate_cents INTEGER NOT NULL,
                    amount_cents INTEGER NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, UNIQUE(owner_id,period)
                );
                CREATE TABLE IF NOT EXISTS ss_submissions (
                    id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES ss_invoices(id),
                    owner_id TEXT NOT NULL, utr TEXT NOT NULL, proof_file TEXT NOT NULL,
                    proof_media_type TEXT NOT NULL, status TEXT NOT NULL,
                    submitted_at TEXT NOT NULL, reviewed_at TEXT, reviewed_by TEXT, remarks TEXT,
                    UNIQUE(owner_id,utr)
                );
                CREATE TABLE IF NOT EXISTS ss_gateway_orders (
                    id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES ss_invoices(id),
                    owner_id TEXT NOT NULL, gateway_id TEXT UNIQUE, amount_cents INTEGER NOT NULL,
                    environment TEXT NOT NULL, status TEXT NOT NULL, payment_url TEXT,
                    created_at TEXT NOT NULL, submission_id TEXT
                );
                CREATE INDEX IF NOT EXISTS ss_gateway_invoice ON ss_gateway_orders(invoice_id);
                CREATE TABLE IF NOT EXISTS ss_direct_settings (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ss_billing_profiles (id TEXT PRIMARY KEY, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ss_reserved_periods (owner_id TEXT NOT NULL, period TEXT NOT NULL, invoice_id TEXT NOT NULL REFERENCES ss_invoices(id), PRIMARY KEY(owner_id,period));
                CREATE TABLE IF NOT EXISTS ss_bank_claims (id TEXT PRIMARY KEY, source TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ss_tax_snapshots (id TEXT PRIMARY KEY REFERENCES ss_invoices(id), invoice_number TEXT NOT NULL UNIQUE, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ss_direct_orders (id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL UNIQUE REFERENCES ss_invoices(id), owner_id TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ss_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor TEXT NOT NULL, action TEXT NOT NULL, subject TEXT NOT NULL,
                    details TEXT NOT NULL, at TEXT NOT NULL
                );
            ''')
            columns={r[1] for r in db.execute('PRAGMA table_info(ss_submissions)').fetchall()}
            if 'bank_verified' not in columns:
                db.execute('ALTER TABLE ss_submissions ADD COLUMN bank_verified INTEGER NOT NULL DEFAULT 0')
            if 'activation_status' not in columns:
                db.execute("ALTER TABLE ss_submissions ADD COLUMN activation_status TEXT NOT NULL DEFAULT 'not_applicable'")
            if 'activation_error' not in columns:
                db.execute("ALTER TABLE ss_submissions ADD COLUMN activation_error TEXT")
            invoice_columns={r[1] for r in db.execute('PRAGMA table_info(ss_invoices)').fetchall()}
            for name, ddl in (
                ('owners','INTEGER NOT NULL DEFAULT 0'),
                ('subtotal_cents','INTEGER NOT NULL DEFAULT 0'),
                ('gst_basis_points','INTEGER NOT NULL DEFAULT 0'),
                ('gst_cents','INTEGER NOT NULL DEFAULT 0'),
                ('billable_users','INTEGER NOT NULL DEFAULT 0')):
                if name not in invoice_columns:
                    db.execute(f'ALTER TABLE ss_invoices ADD COLUMN {name} {ddl}')
            # Existing invoice amounts never change. Their new columns remain 0,
            # marking historical rows that predate owner+GST billing.


    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=20)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA busy_timeout=20000')
        return db

    @staticmethod
    def obj(row):
        return dict(row) if row is not None else None

    def audit(self, db, actor: str, action: str, subject: str, details: object):
        db.execute('INSERT INTO ss_audit(actor,action,subject,details,at) VALUES(?,?,?,?,?)',
                   (actor, action, subject, json.dumps(details), utcnow()))

    def setting(self,key,default=None,db=None):
        if db is None:
            with self.connect() as c:return self.setting(key,default,c)
        row=db.execute('SELECT payload FROM ss_direct_settings WHERE id=?',(key,)).fetchone()
        return json.loads(row['payload']) if row else default

    def save_setting(self,actor,key,value):
        with self.lock,self.connect() as db:
            db.execute('INSERT INTO ss_direct_settings(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(key,json.dumps(value)))
            self.audit(db,actor,'configuration_updated',key,value)
        return value

    def profile(self,owner,db=None):
        if db is None:
            with self.connect() as c:return self.profile(owner,c)
        row=db.execute('SELECT payload FROM ss_billing_profiles WHERE id=?',(owner,)).fetchone()
        return json.loads(row['payload']) if row else None

    def save_profile(self,owner,value):
        with self.lock,self.connect() as db:
            db.execute('INSERT INTO ss_billing_profiles(id,payload) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(owner,json.dumps(value)))
            self.audit(db,owner,'billing_profile_updated',owner,{})
        return value

    def tax(self,db=None):
        # Enforce the new policy without rewriting historical configuration or invoices.
        return {**self.setting('tax',direct.TaxConfig().model_dump(),db),
                'enabled':True,'rate_bps':GST_BASIS_POINTS,'inclusive':False}
    def upi(self):
        # Respect explicit administrator disable. If no direct configuration
        # was ever saved, an explicitly enabled legacy corporate QR with valid
        # payee / UPI metadata is already an authorized payment destination.
        explicit=self.setting('upi',None)
        if explicit is not None:return explicit
        qr=self.qr()
        if qr and qr.get('enabled'):
            try:return direct.upi_values(direct.UPIConfig(upi_id=qr.get('upi_id') or '',payee=qr.get('beneficiary') or '',enabled=True))
            except HTTPException:pass
        return direct.UPIConfig(upi_id='',payee='',enabled=False).model_dump()
    def seed_corporate_upi(self):
        """Opt-in one-time bootstrap; never override an administrator decision."""
        if os.getenv('STAYSYNC_CORPORATE_UPI_ENABLED')!='1':return False
        with self.lock:
            if self.setting('upi',None) is not None or self.qr() is not None:return False
            config=direct.upi_values(direct.UPIConfig(
                upi_id=os.getenv('STAYSYNC_CORPORATE_UPI_ID',''),
                payee=os.getenv('STAYSYNC_CORPORATE_UPI_PAYEE',''),enabled=True))
            self.save_setting('deployment-bootstrap','upi',config)
            return True

    def pricing(self):
        return {'slabs':[{'max':n,'rate':rate} for n,rate in RESIDENT_SLABS],
                'bed_rate':'0.00','owner_rate':rupees(FIXED_OWNER_RATE_CENTS),'resident_rate':None,
                'owner_rate_cents':FIXED_OWNER_RATE_CENTS,'resident_rate_cents':None,
                'large_resident_rate_cents':LEGACY_LARGE_RESIDENT_RATE_CENTS,
                'gst_rate_percent':'18.00','tax_enabled':True,'prices_include_tax':False,
                'policy':PRICING_POLICY}
    def set_pricing(self,actor,bed_rate,resident_rate):
        raise ValueError('New subscription pricing uses the published resident volume tiers')
    def plan_catalog(self, owner):
        """All tiers include the same features; resident count determines the rate."""
        names=['Starter','Growth','Business','Scale','Enterprise']
        features=['Property, rooms and resident management','Rent, dues and payment tracking','Staff and daily operations','Community, announcements and complaints','Reports and expense tracking','Short-stay management where available','Support and account security']
        plans=[];minimum=1
        for name,(maximum,rate) in zip(names,(*RESIDENT_SLABS,(None,LEGACY_LARGE_RESIDENT_RATE_CENTS))):
            plans.append({'id':name.lower(),'name':name,'min_residents':minimum,'max_residents':maximum,
                          'rate_cents':rate,'features':features,'legacy_rate':maximum is None})
            if maximum is not None:minimum=maximum+1
        return plans

    def quote(self,owner,residents,owners=0,db=None,strict=False,months=1):
        if db is None:
            with self.connect() as c:return self.quote(owner,residents,owners,c,strict,months)
        if months not in (1,3,12):raise ValueError('Choose monthly, quarterly or annual billing')
        result=calculate_invoice(residents,owners)
        tax=self.tax(db);profile=self.profile(owner,db)
        # Preserve previously authorized discounts. Historical invoices are immutable.
        owner_charge=result['owner_charge_cents']*months
        resident_charge=result['resident_charge_cents']*months
        gross=owner_charge+resident_charge
        discount_bps=self.setting('discount:'+owner,0,db)
        discount=(gross*discount_bps+5000)//10000
        net=gross-discount
        gst=(net*GST_BASIS_POINTS+5000)//10000
        try:direct.tax_values(direct.TaxConfig(**tax));supplier_required=False
        except (HTTPException,ValueError):supplier_required=True
        result.update(months=months,owner_charge_cents=owner_charge,resident_charge_cents=resident_charge,
                      gross_cents=gross,discount_cents=discount,
                      profile_required=not bool(profile),supplier_required=supplier_required,
                      gst_basis_points=GST_BASIS_POINTS,subtotal_cents=net,gst_cents=gst,amount_cents=net+gst,
                      quote_available=bool(profile) and not supplier_required)
        if result['profile_required'] or supplier_required:
            if strict:
                raise ValueError('GST billing profile required' if result['profile_required'] else 'Supplier GST registration must be configured by the administrator')
            return result
        tax_details=direct.tax_breakdown(net,tax,profile)
        # Subscription GST is rounded once on the combined net subtotal. Allocate
        # a possible one-paise component residual so the displayed estimate,
        # confirmed invoice and UPI amount agree exactly (even with discounts).
        if profile['state']==tax['state']:
            tax_details['sgst_cents']=gst-tax_details['cgst_cents']
        else:
            tax_details['igst_cents']=gst
        tax_details.update(gst_cents=gst,amount_cents=net+gst)
        return result|tax_details
    def snapshot(self,invoice_id,db=None):
        if db is None:
            with self.connect() as c:return self.snapshot(invoice_id,c)
        row=db.execute('SELECT invoice_number,payload FROM ss_tax_snapshots WHERE id=?',(invoice_id,)).fetchone()
        return {'invoice_number':row['invoice_number'],**json.loads(row['payload'])} if row else None
    def checkout(self,owner,invoice_id):
        with self.lock,self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            i=db.execute('SELECT * FROM ss_invoices WHERE id=? AND owner_id=?',(invoice_id,owner)).fetchone()
            if not i:raise LookupError('Invoice not found')
            if i['status']=='paid':raise ValueError('Invoice already paid')
            if db.execute("SELECT 1 FROM ss_submissions WHERE invoice_id=? AND status='pending'",(invoice_id,)).fetchone():raise ValueError('Payment awaiting bank verification')
            if db.execute("SELECT 1 FROM ss_gateway_orders WHERE invoice_id=? AND status IN ('creating','pending','under_review')",(invoice_id,)).fetchone():raise ValueError('Historical gateway order unresolved; administrator reconciliation required')
            existing=db.execute('SELECT id,payload FROM ss_direct_orders WHERE invoice_id=?',(invoice_id,)).fetchone()
            if existing:cfg=json.loads(existing['payload']);ref=existing['id']
            else:
                cfg=self.upi();ref='MG'+uuid.uuid4().hex[:22]
                direct.payment_uri(cfg,ref,i['amount_cents'],'Stay Sync Manage subscription')
                db.execute('INSERT INTO ss_direct_orders VALUES(?,?,?,?,?)',(ref,invoice_id,owner,json.dumps(cfg),utcnow()))
                self.audit(db,owner,'direct_order_created',ref,{'invoice_id':invoice_id})
            if not self.upi()['enabled']:raise HTTPException(503,'Corporate UPI payments are disabled')
            if cfg['upi_id']!=self.upi()['upi_id']:raise HTTPException(409,'Receiving account changed; contact administrator before paying this historical order')
            return direct.checkout(cfg,ref,i['amount_cents'],'Stay Sync Manage subscription')

    def attach_durable_qr(self, primary_engine):
        """Persist the platform QR in the authoritative app DB, not ephemeral media."""
        table = Table('staysync_platform_qr', MetaData(),
            Column('singleton', Integer, primary_key=True),
            Column('image_bytes', LargeBinary, nullable=False),
            Column('media_type', String(32), nullable=False),
            Column('beneficiary', String(120), nullable=False),
            Column('upi_id', String(120), nullable=False),
            Column('enabled', Integer, nullable=False),
            Column('updated_at', String(48), nullable=False),
            Column('updated_by', String(120), nullable=False))
        table.create(bind=primary_engine, checkfirst=True)
        self.qr_engine, self.qr_table = primary_engine, table
        # One-time migration of a still-available legacy QR, never overwrites
        # a previously persisted QR. If lost on a redeploy it must be reuploaded.
        with primary_engine.begin() as c:
            if c.execute(select(table.c.singleton).where(table.c.singleton == 1)).first():
                return
        with self.connect() as db:
            legacy = db.execute('SELECT * FROM ss_qr WHERE singleton=1').fetchone()
        if legacy:
            path = self.media_dir / legacy['filename']
            if path.is_file():
                data = path.read_bytes()
                if len(data) <= MAX_QR_BYTES and detected_image(data) == legacy['media_type']:
                    with primary_engine.begin() as c:
                        if not c.execute(select(table.c.singleton).where(table.c.singleton == 1)).first():
                            c.execute(table.insert().values(singleton=1, image_bytes=data,
                                media_type=legacy['media_type'], beneficiary=legacy['beneficiary'],
                                upi_id=legacy['upi_id'], enabled=legacy['enabled'],
                                updated_at=legacy['updated_at'], updated_by=legacy['updated_by']))

    def qr_content(self):
        if self.qr_table is not None:
            table = self.qr_table
            with self.qr_engine.connect() as c:
                row = c.execute(select(table).where(table.c.singleton == 1)).mappings().first()
            if not row or not row['enabled']:
                raise LookupError('Payment QR has not been enabled')
            return bytes(row['image_bytes']), row['media_type']
        path, mime = self.qr_path()
        return path.read_bytes(), mime

    def set_qr(self, actor, data, beneficiary, upi_id):
        if not data or len(data) > MAX_QR_BYTES:
            raise ValueError('QR image must be 1 byte to 2 MB')
        mime = detected_image(data)
        if not mime:
            raise ValueError('QR must be a PNG or JPEG image')
        if self.qr_table is not None:
            table = self.qr_table
            values = dict(image_bytes=data, media_type=mime, beneficiary=beneficiary,
                          upi_id=upi_id, enabled=1, updated_at=utcnow(), updated_by=actor)
            with self.lock, self.qr_engine.begin() as c:
                if c.execute(select(table.c.singleton).where(table.c.singleton == 1)).first():
                    c.execute(update(table).where(table.c.singleton == 1).values(**values))
                else:
                    c.execute(table.insert().values(singleton=1, **values))
            return self.qr()
        extension = '.png' if mime == 'image/png' else '.jpg'
        name = uuid.uuid4().hex + extension
        (self.media_dir / name).write_bytes(data)
        with self.lock, self.connect() as db:
            old = db.execute('SELECT filename FROM ss_qr WHERE singleton=1').fetchone()
            db.execute('INSERT INTO ss_qr VALUES(1,?,?,?,?,1,?,?) ON CONFLICT(singleton) DO UPDATE SET '
                       'filename=excluded.filename,media_type=excluded.media_type,beneficiary=excluded.beneficiary,'
                       'upi_id=excluded.upi_id,enabled=1,updated_at=excluded.updated_at,updated_by=excluded.updated_by',
                       (name, mime, beneficiary, upi_id, utcnow(), actor))
            self.audit(db, actor, 'qr_updated', 'qr', {'beneficiary': beneficiary, 'upi_id': upi_id})
        # Keep old image for a historical forensic trail instead of deleting it.
        return self.qr()

    def qr(self):
        if self.qr_table is not None:
            table = self.qr_table
            with self.qr_engine.connect() as c:
                row = c.execute(select(table).where(table.c.singleton == 1)).mappings().first()
            if not row:
                return None
            return {k: row[k] for k in ('singleton','media_type','beneficiary','upi_id','enabled','updated_at','updated_by')}
        with self.connect() as db:
            row = db.execute('SELECT * FROM ss_qr WHERE singleton=1').fetchone()
        if row is None:
            return None
        d = dict(row)
        d.pop('filename', None)
        return d

    def qr_path(self):
        with self.connect() as db:
            row = db.execute('SELECT filename,media_type,enabled FROM ss_qr WHERE singleton=1').fetchone()
        if not row or not row['enabled']:
            raise LookupError('Payment QR has not been enabled')
        return self.media_dir / row['filename'], row['media_type']

    def set_qr_enabled(self, actor, enabled: bool):
        if self.qr_table is not None:
            table = self.qr_table
            with self.lock, self.qr_engine.begin() as c:
                result = c.execute(update(table).where(table.c.singleton == 1).values(
                    enabled=int(enabled), updated_at=utcnow(), updated_by=actor))
                if result.rowcount == 0:
                    raise LookupError('No QR uploaded')
            return self.qr()
        with self.lock, self.connect() as db:
            changed = db.execute('UPDATE ss_qr SET enabled=?,updated_at=?,updated_by=? WHERE singleton=1',
                                 (int(enabled), utcnow(), actor)).rowcount
            if not changed:
                raise LookupError('No QR uploaded')
            self.audit(db, actor, 'qr_enabled_changed', 'qr', {'enabled': enabled})
        return self.qr()

    def issue_invoice(self, owner_id: str, period: str, beds: int, residents: int, legacy_guard=None, owners: int=1, months:int=1, expected_amount_cents=None, require_single_unpaid=False):
        if not (isinstance(beds, int) and isinstance(residents, int)) or min(beds, residents) < 0:
            raise ValueError('Invalid bed/resident count')
        if len(period) != 7 or period[4] != '-' or not period[:4].isdigit() or not period[5:].isdigit() or not 1 <= int(period[5:]) <= 12:
            raise ValueError('Period must be YYYY-MM')
        with self.lock, self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if months not in (1,3,12):raise ValueError('Invalid billing duration')
            if require_single_unpaid and db.execute("SELECT 1 FROM ss_invoices WHERE owner_id=? AND period<>? AND status='unpaid'",(owner_id,period)).fetchone():raise ValueError('Complete the existing invoice first')
            periods=[f'{(int(period[:4])*12+int(period[5:])-1+j)//12:04d}-{(int(period[5:])-1+j)%12+1:02d}' for j in range(months)]
            existing = db.execute('SELECT * FROM ss_invoices WHERE owner_id=? AND period=?', (owner_id,period)).fetchone()
            if existing:
                if expected_amount_cents is not None:
                    snap=self.snapshot(existing['id'],db) or {}
                    if existing['amount_cents'] != expected_amount_cents or snap.get('months',1) != months:
                        raise ValueError('An invoice already exists. Review your billing history before continuing.')
                return dict(existing)
            for covered in periods:
                if db.execute('SELECT 1 FROM ss_invoices WHERE owner_id=? AND period=?',(owner_id,covered)).fetchone() or db.execute('SELECT 1 FROM ss_reserved_periods WHERE owner_id=? AND period=?',(owner_id,covered)).fetchone():raise ValueError('Billing period already covered by an invoice')
                if legacy_guard and legacy_guard(owner_id,covered):raise ValueError('Existing legacy invoice for this owner/month; do not double bill')
            breakdown = self.quote(owner_id,residents,owners,db,strict=True,months=months)
            breakdown['period_end']=periods[-1]
            if not breakdown['amount_cents']:raise ValueError('No billable people; no payment due')
            amount = breakdown['amount_cents']
            if expected_amount_cents is not None and expected_amount_cents != amount:
                raise ValueError('Price changed. Review the updated price before continuing.')
            invoice_id = uuid.uuid4().hex
            db.execute('''INSERT INTO ss_invoices(
                id,owner_id,period,beds,residents,bed_rate_cents,resident_rate_cents,
                amount_cents,status,created_at,owners,subtotal_cents,gst_basis_points,
                gst_cents,billable_users) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''' ,
                (invoice_id,owner_id,period,beds,residents,0,breakdown['resident_rate_cents'],
                 amount,'unpaid',utcnow(),owners,breakdown['subtotal_cents'],
                 breakdown['gst_basis_points'],breakdown['gst_cents'],breakdown['billable_users']))
            seq=db.execute('SELECT COUNT(*) FROM ss_tax_snapshots').fetchone()[0]+1
            number=f'M{direct.fy()}{seq:010d}'
            for covered in periods:db.execute('INSERT INTO ss_reserved_periods VALUES(?,?,?)',(owner_id,covered,invoice_id))
            db.execute('INSERT INTO ss_tax_snapshots VALUES(?,?,?)',(invoice_id,number,json.dumps(breakdown)))
            self.audit(db,'system','invoice_created',invoice_id,{'owner_id':owner_id,'period':period,**breakdown})
            return dict(db.execute('SELECT * FROM ss_invoices WHERE id=?',(invoice_id,)).fetchone())

    def invoices(self, owner_id=None):
        with self.connect() as db:
            if owner_id is None:
                rows = db.execute('SELECT * FROM ss_invoices ORDER BY period DESC,created_at DESC').fetchall()
            else:
                rows = db.execute('SELECT * FROM ss_invoices WHERE owner_id=? ORDER BY period DESC',(owner_id,)).fetchall()
        return [dict(x)|{'tax_snapshot':self.snapshot(x['id'])} for x in rows]

    def submit(self, owner_id, invoice_id, utr, data):
        utr = utr.strip().upper()
        if not 6 <= len(utr) <= 64 or not all(c.isalnum() or c in '-_/' for c in utr):
            raise ValueError('Invalid UTR/reference number')
        if data and len(data) > MAX_IMAGE_BYTES:raise ValueError('Proof must be at most 5 MB')
        mime = detected_image(data) if data else ''
        if data and not mime:raise ValueError('Proof must be a PNG or JPEG')
        with self.lock, self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            invoice = db.execute('SELECT * FROM ss_invoices WHERE id=? AND owner_id=?',(invoice_id,owner_id)).fetchone()
            if not invoice:
                raise LookupError('Invoice not found for this owner')
            if invoice['status'] == 'paid':
                raise ValueError('Invoice already paid')
            if db.execute("SELECT 1 FROM ss_gateway_orders WHERE invoice_id=? AND status IN ('creating','pending','under_review')",(invoice_id,)).fetchone():
                raise ValueError('Gateway payment pending; check its status first')
            if db.execute("SELECT 1 FROM ss_submissions WHERE invoice_id=? AND status='pending'",(invoice_id,)).fetchone():
                raise ValueError('A payment is already awaiting review')
            if db.execute("SELECT 1 FROM ss_submissions WHERE UPPER(utr)=? AND status IN ('pending','approved')",(utr,)).fetchone():
                raise ValueError('Reference already submitted')
            name=uuid.uuid4().hex+('.png' if mime=='image/png' else '.jpg') if data else ''
            if data:(self.media_dir/name).write_bytes(data)
            sid=uuid.uuid4().hex
            db.execute('INSERT INTO ss_submissions(id,invoice_id,owner_id,utr,proof_file,proof_media_type,status,submitted_at) VALUES(?,?,?,?,?,?,?,?)',
                       (sid,invoice_id,owner_id,utr,name,mime,'pending',utcnow()))
            self.audit(db,owner_id,'payment_submitted',sid,{'invoice_id':invoice_id})
        return {'id':sid,'status':'pending'}

    def submissions(self, owner_id=None):
        with self.connect() as db:
            if owner_id is None:
                rows=db.execute('SELECT * FROM ss_submissions ORDER BY submitted_at DESC').fetchall()
            else:
                rows=db.execute('SELECT * FROM ss_submissions WHERE owner_id=? ORDER BY submitted_at DESC',(owner_id,)).fetchall()
        return [{k:v for k,v in dict(r).items() if k!='proof_file'} for r in rows]

    def proof_path(self,sid,owner_id=None):
        with self.connect() as db:
            if owner_id is None:
                row=db.execute('SELECT proof_file,proof_media_type FROM ss_submissions WHERE id=?',(sid,)).fetchone()
            else:
                row=db.execute('SELECT proof_file,proof_media_type FROM ss_submissions WHERE id=? AND owner_id=?',(sid,owner_id)).fetchone()
        if not row or not row['proof_file']:
            raise LookupError('Payment verified through gateway; no screenshot available')
        return self.media_dir / row['proof_file'],row['proof_media_type']

    def claim_reference(self,db,reference,source):
        ref=reference.strip().upper()
        if not 6<=len(ref)<=100 or not all(c.isalnum() or c in '-_/' for c in ref):raise ValueError('Invalid bank reference')
        existing=db.execute('SELECT source FROM ss_bank_claims WHERE id=?',(ref,)).fetchone()
        if existing and existing['source']!=source:raise ValueError('Bank reference already claimed by another payment')
        if source.startswith('EX:') and db.execute("SELECT 1 FROM ss_submissions WHERE UPPER(utr)=? AND status='approved'",(ref,)).fetchone():raise ValueError('Bank reference already approved in Manage')
        if not existing:db.execute('INSERT INTO ss_bank_claims VALUES(?,?,?)',(ref,source,utcnow()))

    def review(self,actor,sid,approve:bool,remarks:str,bank_verified:bool=False):
        with self.lock,self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            submission=db.execute('SELECT * FROM ss_submissions WHERE id=?',(sid,)).fetchone()
            if not submission:
                raise LookupError('Submission not found')
            if submission['status']!='pending':
                raise ValueError('Submission already reviewed')
            if approve and db.execute("SELECT 1 FROM ss_submissions WHERE UPPER(utr)=UPPER(?) AND status='approved' AND id<>?",(submission['utr'],sid)).fetchone():raise ValueError('Bank reference already approved')
            if approve and not bank_verified:
                raise ValueError('Bank credit must be independently verified before approval')
            if approve:
                invoice=db.execute('SELECT status FROM ss_invoices WHERE id=?',(submission['invoice_id'],)).fetchone()
                if invoice['status']=='paid':
                    raise ValueError('Invoice already paid')
            if approve:self.claim_reference(db,submission['utr'],'MG:'+sid)
            status='approved' if approve else 'rejected'
            db.execute("UPDATE ss_submissions SET status=?,reviewed_at=?,reviewed_by=?,remarks=?,bank_verified=?,activation_status=? WHERE id=?",
                       (status,utcnow(),actor,remarks[:500],int(approve and bank_verified),
                        'pending' if approve else 'not_applicable',sid))
            if approve:
                db.execute("UPDATE ss_invoices SET status='paid' WHERE id=?",(submission['invoice_id'],))
            self.audit(db,actor,'payment_reviewed',sid,{'status':status})
            return {'id':sid,'status':status,'activation_status':'pending' if approve else 'not_applicable'}

    def approved_payment(self,sid):
        with self.connect() as db:
            row=db.execute('SELECT s.id,s.invoice_id,s.owner_id,s.status,s.bank_verified,i.period FROM ss_submissions s JOIN ss_invoices i ON i.id=s.invoice_id WHERE s.id=?',(sid,)).fetchone()
            if not row:return None
            out=dict(row);snap=self.snapshot(row['invoice_id'],db) or {};out['period_end']=snap.get('period_end',out['period']);return out

    def mark_activation(self,sid,status,error=None):
        if status not in ('activated','pending'):raise ValueError('Invalid activation status')
        with self.lock,self.connect() as db:
            db.execute("UPDATE ss_submissions SET activation_status=?,activation_error=? WHERE id=? AND status='approved'",
                       (status,(error or '')[:300] if status=='pending' else None,sid))


class Rates(BaseModel):
    # Optional for new clients; accepted but ignored for old clients.
    bed_rate: Decimal = Field(default=Decimal('0'),ge=0,le=1000000)
    resident_rate: Decimal = Field(ge=0,le=1000000)


class ReferenceClaim(BaseModel):
    reference:str=Field(min_length=6,max_length=100)
    payment_key:str=Field(pattern=r'^EX:[A-Za-z0-9:-]{1,100}$')

class DirectPayment(BaseModel):
    invoice_id:str
    utr:str=Field(min_length=6,max_length=64)

class QRState(BaseModel):
    enabled: bool


class Review(BaseModel):
    approve: bool
    bank_verified: bool = False
    remarks: str = Field(default='',max_length=500)


def create_router(store:BillingStore, principal_dependency:Callable, count_provider:Callable[[str],tuple[int,int]], legacy_guard=None, activate_payment=None, legacy_invoice_provider=None, owner_count_provider=None, entitlement_provider=None):
    """principal_dependency MUST return {'id':str,'role':'platform_admin'|'owner', 'owner_id':str optional}.
    count_provider(owner_id) MUST use existing authoritative app records and exclude inactive residents.
    Both must be implemented by the host application before mounting this router.
    """
    router=APIRouter(prefix='/api/owner-subscriptions',tags=['Owner subscriptions'])

    def owner_or_admin(p=Depends(principal_dependency)):
        if not isinstance(p,dict) or p.get('role') not in ('platform_admin','owner') or not p.get('id'):
            raise HTTPException(403,'Unauthorized role')
        if p['role']=='owner' and not p.get('owner_id'):
            raise HTTPException(403,'Missing owner mapping')
        return p

    def admin(p=Depends(owner_or_admin)):
        if p['role']!='platform_admin':
            raise HTTPException(403,'Platform administrator required')
        return p

    def owner(p=Depends(owner_or_admin)):
        if p['role']!='owner':
            raise HTTPException(403,'PG owner required')
        return p

    @router.get('/admin/settings')
    def settings(p=Depends(admin)):
        return {'pricing':store.pricing(),'qr':store.qr(),'upi':direct.account_preview(store.upi()),'tax':store.tax()}

    @router.put('/admin/pricing')
    def pricing(body:Rates,p=Depends(admin)):
        raise HTTPException(409,'Pricing is defined by the published resident volume tiers')

    @router.post('/admin/qr')
    async def qr_upload(beneficiary:str=Form(...),upi_id:str=Form(...),qr:UploadFile=File(...),p=Depends(admin)):
        if not beneficiary.strip() or len(beneficiary)>120 or not upi_id.strip() or len(upi_id)>120:
            raise HTTPException(400,'Beneficiary and UPI ID required')
        data=await qr.read(MAX_QR_BYTES+1)
        try:
            return store.set_qr(p['id'],data,beneficiary.strip(),upi_id.strip())
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc

    @router.put('/admin/qr/status')
    def qr_status(body:QRState,p=Depends(admin)):
        try:return store.set_qr_enabled(p['id'],body.enabled)
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc

    @router.get('/payment-qr')
    def qr_image(p=Depends(owner_or_admin)):
        try:data,mime=store.qr_content()
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        return Response(content=data,media_type=mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

    @router.post('/internal/claim-reference')
    def claim_reference(body:ReferenceClaim,x_short_stay_key:str=Header(default='')):
        import hmac
        key=os.getenv('SHORT_STAY_INTEGRATION_KEY','')
        if len(key)<32 or not hmac.compare_digest(key,x_short_stay_key):raise HTTPException(403,'Integration authorization required')
        with store.lock,store.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            try:store.claim_reference(con,body.reference,body.payment_key)
            except ValueError as exc:raise HTTPException(409,str(exc)) from exc
        return {'claimed':True}

    @router.put('/admin/discount/{owner_id}')
    def discount(owner_id:str,basis_points:int,p=Depends(admin)):
        if not owner_id.isdigit() or not 0<=basis_points<10000:raise HTTPException(422,'Invalid discount')
        return store.save_setting(p['id'],'discount:'+owner_id,basis_points)

    @router.put('/admin/direct-upi')
    def configure_upi(body:direct.UPIConfig,p=Depends(admin)):
        return store.save_setting(p['id'],'upi',direct.upi_values(body))

    @router.put('/admin/tax')
    def configure_tax(body:direct.TaxConfig,p=Depends(admin)):
        if not body.enabled or body.rate_bps!=GST_BASIS_POINTS or body.inclusive:
            raise HTTPException(422,'GST is fixed at 18% exclusive for new subscriptions')
        return store.save_setting(p['id'],'tax',direct.tax_values(body))

    @router.put('/admin/slabs')
    def configure_slabs(body:direct.SlabConfig,p=Depends(admin)):
        if body.rates!=[rate for _,rate in RESIDENT_SLABS]:raise HTTPException(422,'Use the published resident volume tier rates')
        return store.pricing()['slabs']

    @router.put('/admin/custom-rate/{owner_id}')
    def custom_rate(owner_id:str,rate:int,p=Depends(admin)):
        raise HTTPException(422,'Custom rates are not enabled; use the resident volume pricing policy')

    @router.post('/me/billing-profile')
    def save_profile(body:direct.BillingProfile,p=Depends(owner)):
        return store.save_profile(p['owner_id'],direct.profile_values(body))

    def next_renewal_period(entitlement, current_period):
        paid_until=(entitlement or {}).get('paid_until')
        if (entitlement or {}).get('status')=='paid' and paid_until and paid_until[:7]>=current_period:
            year, month = map(int,paid_until[:7].split('-'))
            return f'{year + (month == 12):04d}-{month % 12 + 1:02d}'
        return current_period

    @router.get('/me')
    def my_subscription(p=Depends(owner)):
        beds,residents=count_provider(p['owner_id']);owners=owner_count_provider(p['owner_id']) if owner_count_provider else 1
        estimate=store.quote(p['owner_id'],residents,owners)
        current_period=datetime.now(direct.IST).strftime('%Y-%m')
        with store.connect() as con:covered=bool(con.execute('SELECT 1 FROM ss_reserved_periods WHERE owner_id=? AND period=?',(p['owner_id'],current_period)).fetchone())
        entitlement=entitlement_provider(p['owner_id']) if entitlement_provider else None
        return {'renewal_period':next_renewal_period(entitlement,current_period),'plans':store.plan_catalog(p['owner_id']),'entitlement':entitlement,'pricing':store.pricing(),'qr':store.qr(),'upi':direct.account_preview(store.upi()),'billing_profile':store.profile(p['owner_id']),'billable_residents':residents,'billable_owners':owners,'billable_users':residents+owners,'current_period':current_period,'current_covered':covered,'estimate':estimate,'beds':beds,'invoices':store.invoices(p['owner_id']),'legacy_invoice':legacy_invoice_provider(p['owner_id']) if legacy_invoice_provider else None,'payments':store.submissions(p['owner_id'])}

    @router.post('/me/direct-order/{invoice_id}')
    def create_direct_order(invoice_id:str,p=Depends(owner)):
        try:return store.checkout(p['owner_id'],invoice_id)
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        except ValueError as exc:raise HTTPException(409,str(exc)) from exc

    @router.get('/invoice/{invoice_id}/document')
    def document(invoice_id:str,p=Depends(owner_or_admin)):
        with store.connect() as con:
            i=con.execute('SELECT * FROM ss_invoices WHERE id=?',(invoice_id,)).fetchone()
            if not i or (p['role']=='owner' and i['owner_id']!=p['owner_id']):raise HTTPException(404,'Invoice not found')
            snap=store.snapshot(invoice_id,con)
            if not snap:raise HTTPException(409,'Historical invoice lacks tax snapshot; use existing records')
            return direct.pdf_document(snap['invoice_number'],i['created_at'],f"Manage subscription {i['period']} through {snap.get('period_end',i['period'])} | {i['residents']} residents, {i['owners']} owners",snap,i['status'])

    @router.get('/admin/gst-report')
    def gst_report(p=Depends(admin)):
        rows=[]
        for i in store.invoices():
            t=i['tax_snapshot']
            if t:rows.append(t|{'date':i['created_at'],'status':i['status'],'customer_gstin':t['customer'].get('gstin',''),'place_of_supply':t['customer'].get('state','')})
        return direct.csv_report(rows)

    @router.get('/me/quote')
    def quote(months:int=1,p=Depends(owner)):
        if months not in (1,3,12):raise HTTPException(422,'Invalid duration')
        beds,residents=count_provider(p['owner_id'])
        owners=owner_count_provider(p['owner_id']) if owner_count_provider else 1
        return store.quote(p['owner_id'],residents,owners,months=months)

    @router.post('/admin/reconcile-statement')
    def statement(body:direct.StatementInput,p=Depends(admin)):
        with store.connect() as con:
            rows=[dict(r) for r in con.execute("SELECT s.id,s.utr AS reference,i.amount_cents AS amount_paise,s.status FROM ss_submissions s JOIN ss_invoices i ON i.id=s.invoice_id")]
        return direct.reconcile_statement(body.csv_text,rows)

    @router.post('/me/invoice/{period}')
    def owner_invoice(period:str,months:int=1,expected_amount_cents:int|None=None,p=Depends(owner)):
        try:
            current_period=datetime.now(direct.IST).strftime('%Y-%m')
            entitlement=entitlement_provider(p['owner_id']) if entitlement_provider else None
            allowed=next_renewal_period(entitlement,current_period)
            if period not in (current_period,allowed):raise ValueError('Choose the current or next uncovered billing period')
            if (entitlement or {}).get('status')=='suspended':raise ValueError('Contact support to review your suspended subscription')
            # Existing invoice remains payable; do not generate a second unpaid
            # renewal while payment verification or reconciliation is pending.
            with store.lock:
                invoices=store.invoices(p['owner_id'])
                if any(i['status']=='unpaid' and i['period']!=period for i in invoices):
                    raise ValueError('Complete the existing invoice first')
                if period==current_period and allowed!=current_period and not any(i['period']==period for i in invoices):
                    raise ValueError('Current subscription is already covered')
                beds,residents=count_provider(p['owner_id'])
                owners = owner_count_provider(p['owner_id']) if owner_count_provider else 1
                return store.issue_invoice(p['owner_id'],period,beds,residents,legacy_guard=legacy_guard,owners=owners,months=months,expected_amount_cents=expected_amount_cents,require_single_unpaid=True)
        except (LookupError,ValueError,TypeError) as exc:
            raise HTTPException(400,str(exc)) from exc

    @router.post('/me/direct-payment')
    def submit_direct_payment(body:DirectPayment,p=Depends(owner)):
        with store.connect() as db:
            if not db.execute('SELECT 1 FROM ss_direct_orders WHERE invoice_id=? AND owner_id=?',(body.invoice_id,p['owner_id'])).fetchone():raise HTTPException(409,'Create payment order first')
        try:return store.submit(p['owner_id'],body.invoice_id,body.utr,b'')
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        except ValueError as exc:raise HTTPException(409,str(exc)) from exc

    @router.post('/me/payments')
    async def submit_payment(invoice_id:str=Form(...),utr:str=Form(...),proof:UploadFile|None=File(None),p=Depends(owner)):
        data=await proof.read(MAX_IMAGE_BYTES+1) if proof else b''
        try:return store.submit(p['owner_id'],invoice_id,utr,data)
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        except ValueError as exc:raise HTTPException(400,str(exc)) from exc

    @router.get('/admin/invoices')
    def all_invoices(p=Depends(admin)):
        return store.invoices()

    @router.get('/admin/payments')
    def all_payments(p=Depends(admin)):
        return store.submissions()

    @router.get('/admin/payments/{sid}/proof')
    def payment_proof(sid:str,p=Depends(admin)):
        try:path,mime=store.proof_path(sid)
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        return FileResponse(path,media_type=mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

    @router.put('/admin/payments/{sid}/review')
    def review(sid:str,body:Review,p=Depends(admin)):
        try:
            if body.approve and legacy_guard:
                pay=store.approved_payment(sid)
                # For pending submissions, resolve period from invoice before approval.
                if pay and legacy_guard(pay['owner_id'],pay['period']):
                    raise ValueError('Legacy invoice exists for this owner/month; reconcile before approval')
            result=store.review(p['id'],sid,body.approve,body.remarks,bank_verified=body.bank_verified)
            if body.approve and activate_payment:
                result['activation']=_reconcile(sid,p['id'])
            return result
        except LookupError as exc:raise HTTPException(404,str(exc)) from exc
        except ValueError as exc:raise HTTPException(409,str(exc)) from exc

    def _reconcile(sid,admin_id):
        payment=store.approved_payment(sid)
        if not payment or payment['status']!='approved':
            raise HTTPException(409,'Payment is not approved')
        if not activate_payment:
            return {'status':'pending','detail':'Activation bridge not configured'}
        try:
            outcome=activate_payment(payment,admin_id)
            store.mark_activation(sid,'activated')
            return outcome
        except Exception:
            logging.getLogger(__name__).exception("Subscription activation failed for submission %s",sid)
            # Fail closed: payment stays approved, but entitlement is not claimed
            # active. Admin can retry after resolving the reported integration issue.
            store.mark_activation(sid,'pending','Activation failed; review backend log and retry')
            return {'status':'pending','detail':'Activation failed; administrator retry required'}

    @router.post('/admin/payments/{sid}/reconcile')
    def retry_activation(sid:str,p=Depends(admin)):
        return _reconcile(sid,p['id'])

    return router
