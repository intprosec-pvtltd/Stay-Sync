# Production rent automation checklist — 6036

The existing one-shot entry point is backend/run_monthly_rent.py. The existing backend's systemd service does not itself schedule this separate script. Inspect any current timers/cron before modifying anything:

    systemctl list-timers --all | grep -Ei 'rent|staysync' || true
    systemctl list-unit-files | grep -Ei 'rent|staysync' || true
    systemctl cat staysync-manage.service

Do not print environment-file contents or keys. Verify and preserve existing DB/media paths and protected production env file. Back up DB and service/timer configuration; check previously configured scheduler and entitlement. Use the same protected dotenv file as the 6036 production backend, with MONTHLY_RENT_AUTOMATION_ENABLED=true. If a timer already exists, update its release-specific working directory, Python path and dotenv path, and set a recurring interval (hourly or more frequent). Do not run two schedules.

For a new timer, a dedicated systemd oneshot service running as staysync can execute the following wrapper using the 6036 virtual environment, with WorkingDirectory set to /opt/staysync-manage/release-6036/backend. Confirm the production env filename and directory first. The wrapper is an example only; adapt to the verified VPS configuration. No secrets belong in the wrapper.

    from dotenv import load_dotenv
    import os
    load_dotenv("/etc/staysync-manage/production-6036.env", override=True)
    assert os.environ.get("STAYSYNC_ENV") == "production"
    assert os.environ.get("DATABASE_URL", "").startswith(("postgresql://", "postgresql+"))
    assert os.environ.get("MONTHLY_RENT_AUTOMATION_ENABLED") == "true"
    from production_config import validate_production
    validate_production()
    from run_monthly_rent import main
    raise SystemExit(main())

Configure the timer for OnCalendar=hourly and Persistent=true; ensure it points to the verified oneshot service. The scheduler uses Asia/Kolkata billing time. Use systemctl daemon-reload, then enable the timer only after testing the identical logic in an isolated QA DB and verifying production entitlement/configuration. Production runtime execution creates real invoices, so do not invoke the job manually just to test its connection. Monitor job logs and verify the next real invoice date with test account/authorized records. No production configuration is changed by this archive.
