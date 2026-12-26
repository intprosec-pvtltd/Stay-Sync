"""Run existing backend test files in isolated temporary QA environments.
Usage from project root: python scripts/run_qa_6029.py
Optional filenames relative to backend: python scripts/run_qa_6029.py tests/test_release_6029.py
Never uses the production database or sends configured provider credentials.
"""
import os, sys, subprocess, tempfile, secrets
from pathlib import Path
root=Path(__file__).resolve().parents[1]
backend=root/'backend'
tests=sys.argv[1:] or [str(p.relative_to(backend)) for p in sorted(backend.glob('test_*.py'))+sorted((backend/'tests').glob('test_*.py'))]
failed=[]
for test in tests:
    with tempfile.TemporaryDirectory(prefix='staysync-qa-6029-') as directory:
        d=Path(directory)
        # Use a minimal, synthetic provider configuration. Ignore any live
        # application auth, billing and SMS values inherited from the shell.
        env={k:v for k,v in os.environ.items() if not any(x in k.upper() for x in ('SECRET','TOKEN','API_KEY','PASSWORD','SMTP','SMS','OTP','2FACTOR','RESEND','DATABASE_URL','COPILOT_LLM','FIREBASE','AWS_','SHORT_STAY_INTEGRATION_KEY'))}
        env.update(DATABASE_URL='sqlite:///'+(d/'test.sqlite').as_posix(), STAYSYNC_SUBSCRIPTION_DB=str(d/'subscriptions.sqlite'),STAYSYNC_SUBSCRIPTION_MEDIA_DIR=str(d/'media'),COMEIN_PRIVATE_STORAGE=str(d/'private'),COMEIN_CHAT_STORAGE=str(d/'chat'),STAYSYNC_ENV='development',STAYSYNC_QA_ONLY='1',DEMO_SEED='true',SECRET_KEY=secrets.token_hex(32),PHONE_OTP_SECRET=secrets.token_hex(32),PLATFORM_ADMIN_JWT_SECRET=secrets.token_hex(32),TRIAL_ENFORCEMENT_ENABLED='false',PUSH_ENABLED='0',ALLOW_LEGACY_EMAIL_REGISTRATION='true',PYTHONPATH=str(backend))
        # Require a clean source folder; main.py loads .env and could otherwise
        # populate sensitive integration settings from a developer's copy.
        if (backend/'.env').exists():
            raise SystemExit('Run QA from an isolated source copy without backend/.env.')
        result=subprocess.run([sys.executable,'-m','pytest','-q','--disable-warnings',test],cwd=backend,env=env)
        if result.returncode:failed.append((test,result.returncode))
print('Files run:',len(tests),'Failed:',failed)
raise SystemExit(1 if failed else 0)
