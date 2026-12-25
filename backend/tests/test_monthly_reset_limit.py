from datetime import datetime, timedelta, timezone
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import main
import phone_auth as pa


IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture
def quota_db(tmp_path, monkeypatch):
    monkeypatch.setenv("PHONE_OTP_SECRET", "monthly-test-secret-" * 4)
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "monthly_quota.db")
    )
    pa.PhoneLimit.__table__.create(engine)
    yield engine
    engine.dispose()


def test_two_requests_per_month(quota_db, monkeypatch):
    now = datetime(2026, 12, 25, 12, tzinfo=IST)
    monkeypatch.setattr(pa.time, "time", lambda: now.timestamp())

    with Session(quota_db) as s:
        pa.monthly_reset_limit(s, "+919876500001")
        pa.monthly_reset_limit(s, "+919876500001")

    with Session(quota_db) as s:
        with pytest.raises(HTTPException) as exc:
            pa.monthly_reset_limit(s, "+919876500001")
        assert exc.value.status_code == 429
        assert "monthly" in exc.value.detail


def test_new_month_resets_quota(quota_db, monkeypatch):
    now = datetime(2026, 12, 31, 23, 59, tzinfo=IST)
    monkeypatch.setattr(pa.time, "time", lambda: now.timestamp())

    with Session(quota_db) as s:
        pa.monthly_reset_limit(s, "+919876500002")
        pa.monthly_reset_limit(s, "+919876500002")

    now = datetime(2027, 1, 1, 0, 0, tzinfo=IST)

    with Session(quota_db) as s:
        pa.monthly_reset_limit(s, "+919876500002")


def test_independent_phone_quotas(quota_db):
    with Session(quota_db) as s:
        pa.monthly_reset_limit(s, "+919876500003")
        pa.monthly_reset_limit(s, "+919876500003")
        pa.monthly_reset_limit(s, "+919876500004")
