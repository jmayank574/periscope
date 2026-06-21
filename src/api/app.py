from __future__ import annotations
import asyncio
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, selectinload

from . import claude_worker
from .dependencies import get_db, get_engine
from .schemas import (
    AgencyResponse,
    AgencySearchResult,
    DraftActionItem,
    FlagTypeBreakdown,
    FlagUpdateRequest,
    HealthResponse,
    IntakeParseRequest,
    IntakeParseResponse,
    MetricsResponse,
    OnboardRequest,
    PeriodDetail,
    PeriodSummary,
    RiskFlagResponse,
)
from ..cms_client import CMSClient
from ..config import settings
from ..models import Agency, Period, RiskFlag

_cms_client: CMSClient | None = None


def _get_cms_client() -> CMSClient:
    global _cms_client
    if _cms_client is None:
        _cms_client = CMSClient()
    return _cms_client

app = FastAPI(title='Periscope', version='0.2.0')

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, 'http://localhost:5173'],
    allow_methods=['GET', 'POST', 'PATCH'],
    allow_headers=['Content-Type'],
)


# ---------------------------------------------------------------------------
# ORM -> schema helpers (explicit, no from_attributes magic)
# ---------------------------------------------------------------------------

def _flag_schema(f: RiskFlag) -> RiskFlagResponse:
    return RiskFlagResponse(
        id=f.id,
        type=f.type,
        dollars_at_risk=float(f.dollars_at_risk),
        severity=f.severity,
        days_remaining=f.days_remaining,
        recommended_action=f.recommended_action,
        draft_text=f.draft_text,
        status=f.status or 'open',
        resolved_at=f.resolved_at,
        resolution_note=f.resolution_note,
    )


def _lupa_visits_needed(p: Period) -> int | None:
    """Visits still needed to clear LUPA, given current projected total. Engine-side only."""
    if p.case_mix_group is None:
        return None
    lupa = next((f for f in p.risk_flags if f.type == 'LUPA risk'), None)
    if lupa is None:
        return None
    projected = p.visits_completed + p.visits_scheduled_remaining
    return max(0, p.case_mix_group.lupa_threshold - projected)


def _period_summary(p: Period) -> PeriodSummary:
    return PeriodSummary(
        id=p.id,
        patient_id=p.patient_id,
        agency_id=p.agency_id,
        agency_name=p.agency.name if p.agency else '',
        case_mix_group_code=p.case_mix_group.code if p.case_mix_group else '',
        period_start=p.period_start,
        period_end=p.period_end,
        payer_type=p.payer_type.value,
        visits_completed=p.visits_completed,
        visits_scheduled_remaining=p.visits_scheduled_remaining,
        visits_needed_for_lupa=_lupa_visits_needed(p),
        patient_name=p.patient_name,
        primary_dx=p.primary_dx,
        total_dollars_at_risk=sum(float(f.dollars_at_risk) for f in p.risk_flags),
        risk_flags=[_flag_schema(f) for f in p.risk_flags],
    )


def _period_detail(p: Period) -> PeriodDetail:
    return PeriodDetail(
        id=p.id,
        patient_id=p.patient_id,
        case_mix_group_code=p.case_mix_group.code if p.case_mix_group else '',
        period_start=p.period_start,
        period_end=p.period_end,
        visits_completed=p.visits_completed,
        visits_scheduled_remaining=p.visits_scheduled_remaining,
        payer_type=p.payer_type.value,
        noa_filed_date=p.noa_filed_date,
        face_to_face_documented=p.face_to_face_documented,
        plan_of_care_signed=p.plan_of_care_signed,
        authorization_on_file=p.authorization_on_file,
        status=p.status.value,
        risk_flags=[_flag_schema(f) for f in p.risk_flags],
        total_dollars_at_risk=sum(float(f.dollars_at_risk) for f in p.risk_flags),
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.api_route('/health', methods=['GET', 'HEAD'], response_model=HealthResponse)
def health():
    return HealthResponse(status='ok')


@app.get('/agencies', response_model=list[AgencyResponse])
def list_agencies(db: Session = Depends(get_db)):
    agencies = db.query(Agency).order_by(Agency.total_dollar_exposure.desc()).all()
    return [
        AgencyResponse(
            id=a.id,
            name=a.name,
            ccn=a.ccn,
            state=a.state,
            total_episodes=a.total_episodes,
            lupa_episodes=a.lupa_episodes,
            lupa_rate=float(a.lupa_rate),
            avg_payment=float(a.avg_payment),
            total_dollar_exposure=float(a.total_dollar_exposure),
        )
        for a in agencies
    ]


@app.get('/agencies/search', response_model=list[AgencySearchResult])
def search_agencies(q: Annotated[str, Query()] = '', db: Session = Depends(get_db)):
    if len(q.strip()) < 2:
        return []
    client = _get_cms_client()
    all_rows = client._get_provider_summary_rows()
    fields = client._provider_summary_fields(all_rows[0])
    q_lower = q.lower().strip()
    from ..cms_client import _CATEGORY_PROVIDER
    matches = [
        r for r in all_rows
        if r.get(fields['summary_category']) == _CATEGORY_PROVIDER
        and (q_lower in str(r.get(fields['provider_name'], '') or '').lower()
             or q_lower == str(r.get(fields['provider_id'], '') or '').strip())
    ]
    matches.sort(key=lambda r: client._safe_int(r.get(fields['total_episodes'])), reverse=True)
    existing_ccns = {a.ccn for a in db.query(Agency).all() if a.ccn}
    results: list[AgencySearchResult] = []
    for row in matches[:10]:
        ccn = str(row.get(fields['provider_id'], '') or '').strip()
        total_eps = client._safe_int(row.get(fields['total_episodes']))
        lupa_eps  = client._safe_int(row.get(fields['lupa_episodes']))
        total_pay = client._safe_float(row.get(fields['total_payment']))
        results.append(AgencySearchResult(
            ccn=ccn,
            name=str(row.get(fields['provider_name'], '') or '').title(),
            state=str(row.get(fields['state'], '') or ''),
            total_episodes=total_eps,
            lupa_rate=lupa_eps / max(1, total_eps),
            avg_payment=total_pay / max(1, total_eps),
            already_onboarded=ccn in existing_ccns,
        ))
    return results


@app.post('/agencies/onboard', response_model=AgencyResponse)
def onboard_agency(body: OnboardRequest, db: Session = Depends(get_db)):
    existing = db.query(Agency).filter(Agency.ccn == body.ccn).first()
    if existing:
        raise HTTPException(status_code=409, detail=f'Agency {body.ccn} is already onboarded')
    from ..main import _seed_one
    _seed_one(get_engine(), _get_cms_client(), f'CCN:{body.ccn}',
              periods_override=body.periods_count)
    # _seed_one opens its own session; refresh this session to see the new row
    db.expire_all()
    agency = db.query(Agency).filter(Agency.ccn == body.ccn).first()
    if agency is None:
        raise HTTPException(status_code=500, detail='Onboarding failed')
    return AgencyResponse(
        id=agency.id,
        name=agency.name,
        ccn=agency.ccn,
        state=agency.state,
        total_episodes=agency.total_episodes,
        lupa_episodes=agency.lupa_episodes,
        lupa_rate=float(agency.lupa_rate),
        avg_payment=float(agency.avg_payment),
        total_dollar_exposure=float(agency.total_dollar_exposure),
    )


@app.get('/metrics', response_model=MetricsResponse)
def get_metrics(
    agency_id: Annotated[int | None, Query()] = None,
    db: Session = Depends(get_db),
):
    from datetime import datetime, timezone, timedelta
    q = db.query(RiskFlag)
    if agency_id is not None:
        q = q.join(Period, RiskFlag.period_id == Period.id).filter(Period.agency_id == agency_id)
    flags = q.all()
    week_ago = datetime.now(timezone.utc) - timedelta(days=7)

    total_at_risk = 0.0
    total_recovered = 0.0
    flags_open = 0
    flags_in_progress = 0
    flags_resolved = 0
    resolved_this_week = 0
    by_type: dict[str, dict] = {}

    for f in flags:
        t = f.type
        if t not in by_type:
            by_type[t] = {'type': t, 'open_count': 0, 'resolved_count': 0,
                          'dollars_open': 0.0, 'dollars_recovered': 0.0}
        dollars = float(f.dollars_at_risk)
        if f.status == 'resolved':
            total_recovered += dollars
            flags_resolved += 1
            by_type[t]['resolved_count'] += 1
            by_type[t]['dollars_recovered'] += dollars
            resolved_at = f.resolved_at
            if resolved_at is not None:
                if resolved_at.tzinfo is None:
                    resolved_at = resolved_at.replace(tzinfo=timezone.utc)
                if resolved_at >= week_ago:
                    resolved_this_week += 1
        else:
            total_at_risk += dollars
            by_type[t]['open_count'] += 1
            by_type[t]['dollars_open'] += dollars
            if f.status == 'in_progress':
                flags_in_progress += 1
            else:
                flags_open += 1

    breakdown = sorted(
        [FlagTypeBreakdown(**v) for v in by_type.values()],
        key=lambda x: x.dollars_open + x.dollars_recovered,
        reverse=True,
    )
    return MetricsResponse(
        total_at_risk_dollars=total_at_risk,
        total_recovered_dollars=total_recovered,
        flags_open=flags_open,
        flags_in_progress=flags_in_progress,
        flags_resolved=flags_resolved,
        resolved_this_week=resolved_this_week,
        by_type=breakdown,
    )


@app.patch('/flags/{flag_id}', response_model=RiskFlagResponse)
def update_flag(flag_id: int, body: FlagUpdateRequest, db: Session = Depends(get_db)):
    from datetime import datetime, timezone
    flag = db.query(RiskFlag).filter(RiskFlag.id == flag_id).first()
    if flag is None:
        raise HTTPException(status_code=404, detail='Flag not found')
    if body.status not in ('open', 'in_progress', 'resolved'):
        raise HTTPException(status_code=422, detail='status must be open, in_progress, or resolved')
    flag.status = body.status
    flag.resolution_note = body.resolution_note
    flag.resolved_at = datetime.now(timezone.utc) if body.status == 'resolved' else None
    db.commit()
    db.refresh(flag)
    return _flag_schema(flag)


@app.get('/periods/at-risk', response_model=list[PeriodSummary])
def at_risk_periods(
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    db: Session = Depends(get_db),
):
    periods = (
        db.query(Period)
        .options(
            selectinload(Period.risk_flags),
            selectinload(Period.case_mix_group),
            selectinload(Period.agency),
        )
        .join(RiskFlag, Period.id == RiskFlag.period_id)
        .filter(RiskFlag.status != 'resolved')
        .distinct()
        .all()
    )
    periods.sort(
        key=lambda p: sum(float(f.dollars_at_risk) for f in p.risk_flags),
        reverse=True,
    )
    return [_period_summary(p) for p in periods[:limit]]


@app.get('/periods/{period_id}', response_model=PeriodDetail)
def get_period(period_id: int, db: Session = Depends(get_db)):
    period = (
        db.query(Period)
        .options(selectinload(Period.risk_flags), selectinload(Period.case_mix_group))
        .filter(Period.id == period_id)
        .first()
    )
    if period is None:
        raise HTTPException(status_code=404, detail='Period not found')
    return _period_detail(period)


@app.post('/periods/{period_id}/draft-action', response_model=list[DraftActionItem])
async def draft_action(period_id: int, db: Session = Depends(get_db)):
    period = (
        db.query(Period)
        .options(selectinload(Period.risk_flags), selectinload(Period.case_mix_group))
        .filter(Period.id == period_id)
        .first()
    )
    if period is None:
        raise HTTPException(status_code=404, detail='Period not found')

    flag_list = period.risk_flags
    facts_list = [
        {
            'patient_id': period.patient_id,
            'dollars_at_risk': f'${float(f.dollars_at_risk):,.2f}',
            'days_remaining': f.days_remaining,
            'visits_completed': period.visits_completed,
            'visits_scheduled_remaining': period.visits_scheduled_remaining,
            'lupa_threshold': (
                period.case_mix_group.lupa_threshold if period.case_mix_group else None
            ),
            'recommended_action': f.recommended_action,
        }
        for f in flag_list
    ]

    # All Claude calls run concurrently — 4-flag period: ~38s serial -> ~9s concurrent
    drafts: list[str] = await asyncio.gather(
        *[
            claude_worker.draft_corrective_action(f.type, facts)
            for f, facts in zip(flag_list, facts_list)
        ]
    )

    results: list[DraftActionItem] = []
    for flag, draft in zip(flag_list, drafts):
        flag.draft_text = draft
        results.append(DraftActionItem(flag_type=flag.type, draft_text=draft))

    db.commit()
    return results


@app.post('/intake/parse', response_model=IntakeParseResponse)
def parse_intake(body: IntakeParseRequest):
    # Claude returns JSON; parse_referral raises 422 on JSONDecodeError
    parsed = claude_worker.parse_referral(body.text)
    # Extract only the expected fields; ignore any extras Claude may have added
    return IntakeParseResponse(
        **{k: parsed.get(k) for k in IntakeParseResponse.model_fields}
    )
