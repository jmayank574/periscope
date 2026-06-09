"""
Shared fixtures for API tests.

Each test function gets a fresh in-memory SQLite DB (function scope) so
that mutations from one test (e.g. draft_text persists) never bleed into another.
"""
import pytest
from datetime import date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from src.models import Base, Agency, CaseMixGroup, Period, RiskFlag, PayerType, PeriodStatus
from src.api.app import app
from src.api.dependencies import get_db


@pytest.fixture
def db():
    # StaticPool: forces all pool checkouts to reuse the same underlying connection.
    # Required for sqlite:///:memory: when endpoints run in FastAPI's thread pool —
    # otherwise each new checkout sees an empty database.
    engine = create_engine(
        'sqlite:///:memory:',
        connect_args={'check_same_thread': False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    agency = Agency(
        name='Test HHA', selector='TEST:HHA',
        total_episodes=500, lupa_episodes=30,
        lupa_rate=0.06, avg_payment=1900.0,
        total_dollar_exposure=950_000.0,
    )
    session.add(agency)
    session.flush()

    cmg = CaseMixGroup(
        agency_id=agency.id, code='3HB21', description='Test group',
        weight=1.0, lupa_threshold=4, avg_per_visit_rate=165.0,
        avg_full_payment=2100.0,
    )
    session.add(cmg)
    session.flush()

    # Period 1 — high risk: LUPA ($2 100) + NOA ($900) = $3 000 total
    p1 = Period(
        patient_id='patient-0001', agency_id=agency.id, case_mix_group_id=cmg.id,
        start_of_care=date.today() - timedelta(days=15),
        period_start=date.today() - timedelta(days=15),
        period_end=date.today() + timedelta(days=14),
        visits_completed=1, visits_scheduled_remaining=1,
        payer_type=PayerType.MEDICARE_FFS,
        noa_filed_date=None, face_to_face_documented=True,
        plan_of_care_signed=True, authorization_on_file=True,
        status=PeriodStatus.OPEN,
    )
    p1.risk_flags = [
        RiskFlag(
            type='LUPA risk', dollars_at_risk=2100.0, severity='critical',
            days_remaining=14, recommended_action='Increase visits to at least 4.',
        ),
        RiskFlag(
            type='NOA risk', dollars_at_risk=900.0, severity='high',
            days_remaining=14, recommended_action='File NOA immediately.',
        ),
    ]

    # Period 2 — low risk: F2F only = $500 total
    p2 = Period(
        patient_id='patient-0002', agency_id=agency.id, case_mix_group_id=cmg.id,
        start_of_care=date.today() - timedelta(days=5),
        period_start=date.today() - timedelta(days=5),
        period_end=date.today() + timedelta(days=24),
        visits_completed=3, visits_scheduled_remaining=2,
        payer_type=PayerType.MEDICARE_FFS,
        noa_filed_date=date.today() - timedelta(days=4),
        face_to_face_documented=False, plan_of_care_signed=True,
        authorization_on_file=True, status=PeriodStatus.OPEN,
    )
    p2.risk_flags = [
        RiskFlag(
            type='Face-to-face missing', dollars_at_risk=500.0, severity='high',
            days_remaining=24, recommended_action='Obtain face-to-face documentation.',
        ),
    ]

    session.add_all([p1, p2])
    session.commit()

    yield session

    session.close()
    engine.dispose()


@pytest.fixture
def client(db):
    def _override():
        yield db

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
