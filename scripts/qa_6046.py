"""Run isolated backend tests without loading a project's live environment."""
import argparse, os, pathlib, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1])
    parser.add_argument('--workers',type=int,default=2,choices=[1,2,3,4])
    args=parser.parse_args()
    source=args.repo.resolve()/'backend'
    qa=pathlib.Path(tempfile.mkdtemp(prefix='StaySync_6046_Backend_QA_'))
    root=qa/'backend';(root/'tests').mkdir(parents=True)
    for p in source.glob('*.py'):shutil.copy2(p,root/p.name)
    shutil.copy2(source/'copilot_knowledge.json',root/'copilot_knowledge.json')
    for p in (source/'tests').glob('*.py'):shutil.copy2(p,root/'tests'/p.name)
    logs=qa/'logs';logs.mkdir()
    files=sorted([*root.glob('test*.py'),*(root/'tests').glob('test*.py')])
    allowed={'SYSTEMROOT','WINDIR','PATH','PATHEXT','TEMP','TMP','USERPROFILE','APPDATA','LOCALAPPDATA','COMSPEC','HOME','LANG','LD_LIBRARY_PATH','PYTHONHOME','SSL_CERT_FILE'}
    def run(file):
        with tempfile.TemporaryDirectory(prefix='ss6046_') as tmp:
            d=pathlib.Path(tmp)
            env={k:v for k,v in os.environ.items() if k.upper() in allowed}
            env.update(PYTHONPATH=os.pathsep.join([str(root),str(root/'tests')]),PYTHONDONTWRITEBYTECODE='1',
                DATABASE_URL='sqlite:///'+(d/'qa.sqlite').as_posix(),STAYSYNC_SUBSCRIPTION_DB=str(d/'subscriptions.sqlite'),
                STAYSYNC_SUBSCRIPTION_MEDIA_DIR=str(d/'media'),COMEIN_PRIVATE_STORAGE=str(d/'private'),COMEIN_CHAT_STORAGE=str(d/'chat'),
                STAYSYNC_ENV='development',STAYSYNC_QA_ONLY='1',DEMO_SEED='true',
                SECRET_KEY='qa-6046-local-test-secret-123456789',PHONE_OTP_SECRET='qa-6046-local-otp-secret-123456789',
                PLATFORM_ADMIN_JWT_SECRET='qa-6046-local-admin-secret-123456789',PUSH_ENABLED='0',
                RESIDENT_INVITE_SMS_ENABLED='0',TRIAL_ENFORCEMENT_ENABLED='false',ALLOW_LEGACY_EMAIL_REGISTRATION='true')
            with (logs/(file.name+'.log')).open('w',encoding='utf-8') as log:
                command=[sys.executable,'-m','pytest','-q','-p','no:cacheprovider','--rootdir='+str(root),
                         '--basetemp='+str(d/'pytest'),str(file)]
                result=subprocess.run(command,cwd=tmp,env=env,stdout=log,stderr=subprocess.STDOUT)
                if result.returncode==5:
                    result=subprocess.run([sys.executable,str(file)],cwd=tmp,env=env,stdout=log,stderr=subprocess.STDOUT)
            print(('PASS' if result.returncode==0 else 'FAIL')+': '+file.name,flush=True)
            return file.name,result.returncode
    with ThreadPoolExecutor(max_workers=args.workers) as pool:results=list(pool.map(run,files))
    failed=[name for name,code in results if code]
    print('Files run:',len(results),'Failed:',failed)
    print('QA logs:',logs)
    return bool(failed)
if __name__=='__main__':sys.exit(main())
