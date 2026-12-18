"""Read-only report for the phone/password rollout. For mutations use provision_login_phones.py."""
import sys
from provision_login_phones import main
if __name__=='__main__':
    if len(sys.argv)!=1:raise SystemExit('Audit takes no arguments. Use provision_login_phones.py for explicit assignments.')
    main()
