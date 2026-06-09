from __future__ import annotations
from datetime import date
from typing import Any, Dict, List

from .config import settings


class RiskFlagData:
    def __init__(self, type: str, dollars_at_risk: float, severity: str, days_remaining: int | None, recommended_action: str):
        self.type = type
        self.dollars_at_risk = round(dollars_at_risk, 2)
        self.severity = severity
        self.days_remaining = days_remaining
        self.recommended_action = recommended_action

    def to_dict(self) -> Dict[str, Any]:
        return {
            'type': self.type,
            'dollars_at_risk': self.dollars_at_risk,
            'severity': self.severity,
            'days_remaining': self.days_remaining,
            'recommended_action': self.recommended_action,
        }


def _severity_by_dollars(dollars: float, urgent: bool = False) -> str:
    if dollars >= 5000 or urgent:
        return 'critical' if dollars >= 2000 else 'high'
    if dollars >= 1500:
        return 'high'
    if dollars >= 500:
        return 'medium'
    return 'low'


def _days_remaining(period_end: date) -> int:
    return max(0, (period_end - date.today()).days)


def _full_payment(group: Dict[str, Any]) -> float:
    if group.get('avg_full_payment', 0.0) > 0:
        return float(group['avg_full_payment'])
    return settings.national_30day_base_rate * float(group.get('weight', 1.0))


def _avg_per_visit_rate(group: Dict[str, Any]) -> float:
    return float(group.get('avg_per_visit_rate', settings.avg_per_visit_rate))


def compute_lupa_risk(period: Dict[str, Any], group: Dict[str, Any]) -> RiskFlagData | None:
    projected_visits = period['visits_completed'] + period['visits_scheduled_remaining']
    threshold = int(group.get('lupa_threshold', settings.default_lupa_threshold))
    if projected_visits >= threshold:
        return None

    full_payment = _full_payment(group)
    lupa_payment = projected_visits * _avg_per_visit_rate(group)
    dollars_at_risk = max(0.0, full_payment - lupa_payment)
    days_remaining = _days_remaining(period['period_end'])
    severity = _severity_by_dollars(dollars_at_risk, urgent=False)
    action = (
        f'Increase visits to at least {threshold} before the 30-day window ends. '
        f'Current projected visits: {projected_visits}.'
    )
    return RiskFlagData(
        type='LUPA risk',
        dollars_at_risk=dollars_at_risk,
        severity=severity,
        days_remaining=days_remaining,
        recommended_action=action,
    )


def compute_noa_risk(period: Dict[str, Any], group: Dict[str, Any]) -> RiskFlagData | None:
    start = period['start_of_care']
    noa = period['noa_filed_date']
    due_date = start + settings.noa_grace_period
    if noa is None:
        dollars = _full_payment(group)
        severity = _severity_by_dollars(dollars, urgent=True)
        return RiskFlagData(
            type='NOA risk',
            dollars_at_risk=dollars,
            severity=severity,
            days_remaining=_days_remaining(period['period_end']),
            recommended_action='File the Notice of Admission within 5 days of start of care.',
        )
    if noa > due_date:
        dollars = _full_payment(group)
        severity = _severity_by_dollars(dollars, urgent=True)
        return RiskFlagData(
            type='NOA late',
            dollars_at_risk=dollars,
            severity=severity,
            days_remaining=_days_remaining(period['period_end']),
            recommended_action='NOA filed late; file within 5 days or pursue correction immediately.',
        )
    return None


def compute_documentation_risk(period: Dict[str, Any], group: Dict[str, Any]) -> List[RiskFlagData]:
    flags: List[RiskFlagData] = []
    full_payment = _full_payment(group)
    if not period['face_to_face_documented']:
        flags.append(RiskFlagData(
            type='Face-to-face missing',
            dollars_at_risk=full_payment,
            severity=_severity_by_dollars(full_payment, urgent=True),
            days_remaining=_days_remaining(period['period_end']),
            recommended_action='Obtain face-to-face documentation before claim submission.',
        ))
    if not period['plan_of_care_signed']:
        flags.append(RiskFlagData(
            type='Plan-of-care missing',
            dollars_at_risk=full_payment,
            severity=_severity_by_dollars(full_payment, urgent=True),
            days_remaining=_days_remaining(period['period_end']),
            recommended_action='Secure a signed plan of care immediately.',
        ))
    return flags


def compute_authorization_risk(period: Dict[str, Any], group: Dict[str, Any]) -> RiskFlagData | None:
    if period['payer_type'] != 'Medicare Advantage':
        return None
    if period['authorization_on_file']:
        return None
    full_payment = _full_payment(group)
    return RiskFlagData(
        type='Authorization missing',
        dollars_at_risk=full_payment,
        severity=_severity_by_dollars(full_payment, urgent=True),
        days_remaining=_days_remaining(period['period_end']),
        recommended_action='Obtain Medicare Advantage authorization before claim submission.',
    )


def score_period(period: Dict[str, Any], group: Dict[str, Any]) -> List[RiskFlagData]:
    flags: List[RiskFlagData] = []
    lupa = compute_lupa_risk(period, group)
    if lupa:
        flags.append(lupa)
    noa = compute_noa_risk(period, group)
    if noa:
        flags.append(noa)
    flags.extend(compute_documentation_risk(period, group))
    auth = compute_authorization_risk(period, group)
    if auth:
        flags.append(auth)
    return flags
