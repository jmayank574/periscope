from __future__ import annotations
import asyncio
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, selectinload

from . import claude_worker
from .dependencies import get_db
from .schemas import (
    DraftActionItem,
    HealthResponse,
    IntakeParseRequest,
    IntakeParseResponse,
    PeriodDetail,
    PeriodSummary,
    RiskFlagResponse,
)
from ..config import settings
from ..models import Period, RiskFlag

app = FastAPI(title='Periscope', version='0.2.0')

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, 'http://localhost:5173'],
    allow_methods=['GET', 'POST'],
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
        case_mix_group_code=p.case_mix_group.code if p.case_mix_group else '',
        period_start=p.period_start,
        period_end=p.period_end,
        payer_type=p.payer_type.value,
        visits_completed=p.visits_completed,
        visits_scheduled_remaining=p.visits_scheduled_remaining,
        visits_needed_for_lupa=_lupa_visits_needed(p),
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


@app.get('/periods/at-risk', response_model=list[PeriodSummary])
def at_risk_periods(
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    db: Session = Depends(get_db),
):
    periods = (
        db.query(Period)
        .options(selectinload(Period.risk_flags), selectinload(Period.case_mix_group))
        .join(RiskFlag, Period.id == RiskFlag.period_id)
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
