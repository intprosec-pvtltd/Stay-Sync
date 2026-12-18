"""Audit/assign login identifiers without claiming SMS verification. Run with correct DB configuration.
Use --apply only after reviewing the audit. Existing bindings are immutable. No passwords printed.
"""
import argparse, getpass, time
from collections import Counter
from fastapi import HTTPException
from sqlalchemy import select
from main import SessionLocal, User, passwords
from v3_api import meta, put
from phone_auth import VerifiedPhone, normalize_phone, assign_login_phone

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--apply',action='store_true',help='Assign unique existing contact numbers after operator review')
    p.add_argument('--user-id',type=int,help='Assign a reviewed number to one existing account')
    p.add_argument('--email',help='Operator lookup of an existing account, not a sign-in method')
    p.add_argument('--phone',help='Reviewed mobile number; used with --user-id and --apply')
    p.add_argument('--reset-password',action='store_true',help='After offline identity verification, set temporary password for one account; prompts privately')
    args=p.parse_args()
    if args.user_id and args.email:p.error('Use one account selector')
    if args.reset_password:
        if not (args.user_id or args.email) or args.phone or not args.apply:p.error('Reset requires account selector and --apply, without --phone')
    elif bool(args.user_id or args.email)!=bool(args.phone):p.error('Account selector and --phone must be supplied together')
    with SessionLocal() as s:
        if args.user_id or args.email:
            if not args.apply:p.error('Individual assignment requires --apply')
            u=s.get(User,args.user_id) if args.user_id else s.scalar(select(User).where(User.email==args.email.strip().lower()))
            if not u:p.error('Unknown account ID')
            if args.reset_password:
                if not s.get(VerifiedPhone,u.id):p.error('Assign a login number first')
                print('Only continue after verifying account-holder identity via approved support procedure.')
                if input('Type VERIFIED to continue: ')!='VERIFIED':p.error('Cancelled')
                password=getpass.getpass('Temporary password (12+ characters): ')
                if not 12<=len(password)<=128 or password!=getpass.getpass('Confirm temporary password: '):p.error('Password invalid or mismatched')
                u.password_hash=passwords.hash(password)
                put(s,u.tenant_id,'onboarding',u.id,{**meta(s,u.tenant_id,'onboarding',u.id),'must_change':True,'expires':time.time()+72*3600})
                put(s,u.tenant_id,'security',u.id,{'changed_at':time.time()})
                s.commit();print('Temporary password set; previous sessions invalidated. Share securely.');return
            assign_login_phone(s,u,args.phone);s.commit();print('Assigned login number for account',u.id);return
        users=s.scalars(select(User)).all()
        rows=s.scalars(select(VerifiedPhone)).all()
        assigned={x.user_id:x.phone for x in rows};reserved=set(assigned.values());candidates={};issues={}
        for u in users:
            if u.id in assigned:continue
            raw=meta(s,u.tenant_id,'profile',u.id).get('phone','')
            if not raw:issues[u.id]='missing';continue
            try:candidates[u.id]=normalize_phone(raw)
            except HTTPException:issues[u.id]='invalid'
        counts=Counter(candidates.values())
        ready={}
        for uid,phone in candidates.items():
            if counts[phone]>1 or phone in reserved:issues[uid]='duplicate or already reserved'
            else:ready[uid]=phone
        print('Accounts:',len(users),'Already assigned:',len(assigned),'Ready:',len(ready),'Needs review:',len(issues))
        for uid,reason in sorted(issues.items()):print('Account ID',uid,reason)
        if args.apply:
            for uid,phone in ready.items():assign_login_phone(s,s.get(User,uid),phone)
            s.commit();print('Assigned:',len(ready),'(SMS ownership not verified)')
        else:print('Audit only. Review contact numbers before running --apply.')
if __name__=='__main__':main()
