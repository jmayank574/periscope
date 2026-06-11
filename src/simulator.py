from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from random import Random
from typing import Any, Dict, Iterable, List

from .config import settings


@dataclass
class SimulatedPeriod:
    patient_id: str
    case_mix_group_code: str
    start_of_care: date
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


def _normalize_group_snapshot(group: Dict[str, Any]) -> Dict[str, Any]:
    full_payment = float(group.get('avg_full_payment', 0.0))
    if full_payment <= 0:
        full_payment = settings.default_clipped_full_payment
    weight = full_payment / settings.national_30day_base_rate
    threshold = max(2, min(6, round(weight * 3) + 2))  # PDGM regulatory max is 6
    return {
        'code': group['code'],
        'description': group.get('description', ''),
        'avg_full_payment': full_payment,
        'weight': weight,
        'lupa_threshold': threshold,
        'avg_per_visit_rate': settings.avg_per_visit_rate,
        'episode_count': group.get('episode_count', 0),
    }


def generate_open_periods(snapshot: Dict[str, Any], count: int | None = None) -> List[SimulatedPeriod]:
    if count is None:
        total_eps = snapshot.get('total_episodes') or snapshot.get('agency_totals', {}).get('total_episodes', 0)
        raw = max(25, int(total_eps * settings.default_open_period_fraction))
        count = min(raw, settings.max_simulated_periods)
    groups = snapshot['case_mix_groups'][:12] or []
    normalized = [_normalize_group_snapshot(group) for group in groups if group.get('code')]
    if not normalized:
        normalized = [{
            'code': 'DEFAULT',
            'description': 'Default case mix',
            'avg_full_payment': settings.national_30day_base_rate,
            'weight': 1.0,
            'lupa_threshold': 4,
            'avg_per_visit_rate': settings.avg_per_visit_rate,
            'episode_count': 1,
        }]

    total_episodes = sum(group['episode_count'] for group in normalized)
    weights = [max(1, group['episode_count']) for group in normalized]

    selector = snapshot.get('provider_selector', '')
    agency_seed = sum(ord(c) * (i + 1) for i, c in enumerate(selector)) % (2 ** 16)
    rng = Random(settings.random_seed ^ agency_seed)
    schedule = []

    # Independent pools — overlaps now happen by chance, not by construction.
    # A period can have a missing NOA or unsigned POC without being LUPA-at-risk.
    def _pool(pct: int) -> set:
        return set(rng.sample(range(count), max(1, count * pct // 100)))

    lupa_set = _pool(20)   # ~20% projected short of visit threshold
    noa_set  = _pool(8)    # ~8%  NOA filed late or missing
    f2f_set  = _pool(6)    # ~6%  face-to-face not documented
    poc_set  = _pool(6)    # ~6%  plan-of-care unsigned
    auth_set = _pool(5)    # ~5%  MA auth missing (filtered to MA payers below)

    payer_choices = ['Medicare FFS'] * 80 + ['Medicare Advantage'] * 20

    for index in range(count):
        group = rng.choices(normalized, weights=weights, k=1)[0]
        patient_id = f'patient-{index + 1:04d}'
        start_of_care = date.today() - timedelta(days=rng.randint(0, 29))
        period_start = start_of_care
        period_end = start_of_care + timedelta(days=29)

        threshold = group['lupa_threshold']
        if index in lupa_set:
            visits_completed = rng.randint(0, max(0, threshold - 1))
            visits_scheduled_remaining = rng.randint(0, max(0, threshold - 1 - visits_completed))
        else:
            proj = rng.randint(threshold, max(threshold + 5, threshold + 2))
            visits_completed = rng.randint(max(0, threshold - 2), proj)
            visits_scheduled_remaining = max(0, proj - visits_completed)

        payer_type = rng.choice(payer_choices)
        if index in noa_set:
            noa_filed_date = start_of_care + timedelta(days=rng.randint(6, 12))
        else:
            noa_filed_date = start_of_care + timedelta(days=rng.randint(0, 4))

        face_to_face_documented = index not in f2f_set
        plan_of_care_signed     = index not in poc_set
        authorization_on_file   = not (payer_type == 'Medicare Advantage' and index in auth_set)

        schedule.append(SimulatedPeriod(
            patient_id=patient_id,
            case_mix_group_code=group['code'],
            start_of_care=start_of_care,
            period_start=period_start,
            period_end=period_end,
            visits_completed=visits_completed,
            visits_scheduled_remaining=visits_scheduled_remaining,
            payer_type=payer_type,
            noa_filed_date=noa_filed_date,
            face_to_face_documented=face_to_face_documented,
            plan_of_care_signed=plan_of_care_signed,
            authorization_on_file=authorization_on_file,
            status='open',
        ))
    return schedule
