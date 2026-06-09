from __future__ import annotations
from datetime import date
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


class PeriodSummary(BaseModel):
    id: int
    patient_id: str
    case_mix_group_code: str
    period_start: date
    period_end: date
    payer_type: str
    visits_completed: int
    visits_scheduled_remaining: int
    visits_needed_for_lupa: int | None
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
