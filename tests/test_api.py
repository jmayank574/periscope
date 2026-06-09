"""
Phase 2 API tests — Anthropic client is always mocked; no live calls.

Invariant under test: draft_action persists draft_text but leaves
engine-computed dollars_at_risk unchanged.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from src.models import Period, RiskFlag


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_client(text: str) -> MagicMock:
    """Sync Anthropic client mock (used by parse_referral)."""
    m = MagicMock()
    m.messages.create.return_value = MagicMock(content=[MagicMock(text=text)])
    return m


def _mock_async_client(text: str) -> MagicMock:
    """Async Anthropic client mock (used by draft_corrective_action)."""
    m = MagicMock()
    m.messages.create = AsyncMock(
        return_value=MagicMock(content=[MagicMock(text=text)])
    )
    return m


DRAFT_TEXT = 'Please schedule the remaining visits before the 30-day window closes.'

_VALID_PARSE_JSON = json.dumps({
    'patient_name': 'Jane Smith',
    'patient_id': 'JS-001',
    'referral_source': 'Dr. Patel',
    'primary_dx': 'I10',
    'requested_disciplines': ['SN', 'PT'],
    'start_of_care_date': '2026-06-15',
    'payer': 'Medicare FFS',
    'plan': None,
    'auth_number': None,
})


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

def test_health(client):
    resp = client.get('/health')
    assert resp.status_code == 200
    assert resp.json() == {'status': 'ok'}


# ---------------------------------------------------------------------------
# GET /periods/at-risk  — ordering and limit
# ---------------------------------------------------------------------------

def test_at_risk_sorted_by_dollars_desc(client):
    resp = client.get('/periods/at-risk')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    # patient-0001 has $3 000; patient-0002 has $500 — must be first
    assert data[0]['patient_id'] == 'patient-0001'
    assert data[1]['patient_id'] == 'patient-0002'
    assert data[0]['total_dollars_at_risk'] == 3000.0
    assert data[1]['total_dollars_at_risk'] == 500.0


def test_at_risk_limit(client):
    resp = client.get('/periods/at-risk?limit=1')
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]['patient_id'] == 'patient-0001'


def test_at_risk_includes_risk_flags(client):
    resp = client.get('/periods/at-risk')
    assert resp.status_code == 200
    flags = resp.json()[0]['risk_flags']
    assert len(flags) == 2
    assert {f['type'] for f in flags} == {'LUPA risk', 'NOA risk'}


def test_at_risk_includes_visits_fields(client):
    resp = client.get('/periods/at-risk')
    assert resp.status_code == 200
    p = resp.json()[0]  # patient-0001 has LUPA flag and lupa_threshold=4, projected=2
    assert p['visits_completed'] == 1
    assert p['visits_scheduled_remaining'] == 1
    assert p['visits_needed_for_lupa'] == 2  # max(0, 4 - (1+1))


def test_at_risk_no_lupa_flag_gives_null_visits_needed(client):
    resp = client.get('/periods/at-risk')
    assert resp.status_code == 200
    p = next(d for d in resp.json() if d['patient_id'] == 'patient-0002')
    assert p['visits_needed_for_lupa'] is None  # only Face-to-face flag, no LUPA


# ---------------------------------------------------------------------------
# GET /periods/{id}
# ---------------------------------------------------------------------------

def test_get_period_returns_full_detail(client, db):
    pid = db.query(Period).filter_by(patient_id='patient-0001').first().id
    resp = client.get(f'/periods/{pid}')
    assert resp.status_code == 200
    data = resp.json()
    assert data['patient_id'] == 'patient-0001'
    assert data['visits_completed'] == 1
    assert data['visits_scheduled_remaining'] == 1
    assert data['case_mix_group_code'] == '3HB21'
    assert len(data['risk_flags']) == 2


def test_get_period_404(client):
    resp = client.get('/periods/99999')
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /periods/{id}/draft-action
# ---------------------------------------------------------------------------

def test_draft_action_returns_one_item_per_flag(client, db):
    pid = db.query(Period).filter_by(patient_id='patient-0001').first().id

    with patch('src.api.claude_worker._get_async_client', return_value=_mock_async_client(DRAFT_TEXT)):
        resp = client.post(f'/periods/{pid}/draft-action')

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2  # period-0001 has 2 flags
    for item in data:
        assert 'flag_type' in item
        assert item['draft_text'] == DRAFT_TEXT


def test_draft_action_persists_draft_text(client, db):
    pid = db.query(Period).filter_by(patient_id='patient-0001').first().id

    with patch('src.api.claude_worker._get_async_client', return_value=_mock_async_client(DRAFT_TEXT)):
        client.post(f'/periods/{pid}/draft-action')

    db.expire_all()
    flags = db.query(RiskFlag).filter_by(period_id=pid).all()
    assert len(flags) == 2
    assert all(f.draft_text == DRAFT_TEXT for f in flags)


def test_draft_action_does_not_alter_engine_dollars(client, db):
    """Engine-computed dollars_at_risk must survive a draft_action call unchanged."""
    pid = db.query(Period).filter_by(patient_id='patient-0001').first().id

    before = {
        f.id: float(f.dollars_at_risk)
        for f in db.query(RiskFlag).filter_by(period_id=pid).all()
    }

    with patch('src.api.claude_worker._get_async_client', return_value=_mock_async_client(DRAFT_TEXT)):
        client.post(f'/periods/{pid}/draft-action')

    db.expire_all()
    after = {
        f.id: float(f.dollars_at_risk)
        for f in db.query(RiskFlag).filter_by(period_id=pid).all()
    }
    assert before == after


def test_draft_action_404(client):
    resp = client.post('/periods/99999/draft-action')
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# POST /intake/parse
# ---------------------------------------------------------------------------

def test_intake_parse_valid_input(client):
    with patch('src.api.claude_worker._get_client', return_value=_mock_client(_VALID_PARSE_JSON)):
        resp = client.post('/intake/parse', json={'text': 'Jane Smith referral from Dr. Patel...'})

    assert resp.status_code == 200
    data = resp.json()
    assert data['patient_name'] == 'Jane Smith'
    assert data['primary_dx'] == 'I10'
    assert data['requested_disciplines'] == ['SN', 'PT']
    assert data['start_of_care_date'] == '2026-06-15'
    assert data['auth_number'] is None


def test_intake_parse_fence_wrapped_json_is_accepted(client):
    # Model sometimes wraps JSON in ```json fences despite being told not to.
    # _strip_fences must recover without a 422.
    fenced = '```json\n' + _VALID_PARSE_JSON + '\n```'
    with patch('src.api.claude_worker._get_client', return_value=_mock_client(fenced)):
        resp = client.post('/intake/parse', json={'text': 'some referral'})

    assert resp.status_code == 200
    assert resp.json()['patient_name'] == 'Jane Smith'


def test_intake_parse_422_on_non_json_model_output(client):
    garbage = 'I cannot parse that referral at this time. Please try again.'
    with patch('src.api.claude_worker._get_client', return_value=_mock_client(garbage)):
        resp = client.post('/intake/parse', json={'text': 'some referral text'})

    assert resp.status_code == 422
    detail = resp.json()['detail']
    assert 'not valid JSON' in detail['message']
    assert detail['raw'] == garbage
