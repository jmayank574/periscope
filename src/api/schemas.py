from __future__ import annotations
from datetime import date, datetime
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str


class RiskFlagResponse(BaseModel):
    id: int
    type: str
    dollars_at_risk: float
    severity: str
    days_remaining: int | None
    recommended_action: str
    draft_text: str | None
    status: str = 'open'
    resolved_at: datetime | None = None
    resolution_note: str | None = None


class FlagUpdateRequest(BaseModel):
    status: str
    resolution_note: str | None = None


class AgencyResponse(BaseModel):
    id: int
    name: str
    ccn: str | None
    state: str | None
    total_episodes: int
    lupa_episodes: int
    lupa_rate: float
    avg_payment: float
    total_dollar_exposure: float


class PeriodSummary(BaseModel):
    id: int
    patient_id: str
    agency_id: int
    agency_name: str
    case_mix_group_code: str
    period_start: date
    period_end: date
    payer_type: str
    visits_completed: int
    visits_scheduled_remaining: int
    visits_needed_for_lupa: int | None
    patient_name: str | None = None
    primary_dx: str | None = None
    total_dollars_at_risk: float
    risk_flags: list[RiskFlagResponse]


class PeriodDetail(BaseModel):
    id: int
    patient_id: str
    case_mix_group_code: str
    period_start: date
    period_end: date
    visits_completed: int
    visits_scheduled_remaining: int
    payer_type: str
    noa_filed_date: date | None
    face_to_face_documented: bool
    plan_of_care_signed: bool
    authorization_on_file: bool
    status: str
    risk_flags: list[RiskFlagResponse]
    total_dollars_at_risk: float


class DraftActionItem(BaseModel):
    flag_type: str
    draft_text: str


class AgencySearchResult(BaseModel):
    ccn: str
    name: str
    state: str
    total_episodes: int
    lupa_rate: float
    avg_payment: float
    already_onboarded: bool


class OnboardRequest(BaseModel):
    ccn: str
    periods_count: int = 7


class FlagTypeBreakdown(BaseModel):
    type: str
    open_count: int
    resolved_count: int
    dollars_open: float
    dollars_recovered: float


class MetricsResponse(BaseModel):
    total_at_risk_dollars: float
    total_recovered_dollars: float
    flags_open: int
    flags_in_progress: int
    flags_resolved: int
    resolved_this_week: int
    by_type: list[FlagTypeBreakdown]


class IntakeParseRequest(BaseModel):
    text: str


class IntakeParseResponse(BaseModel):
    patient_name: str | None = None
    patient_id: str | None = None
    referral_source: str | None = None
    primary_dx: str | None = None
    requested_disciplines: list[str] | None = None
    start_of_care_date: str | None = None
    payer: str | None = None
    plan: str | None = None
    auth_number: str | None = None
