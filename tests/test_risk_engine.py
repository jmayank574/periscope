from datetime import date, timedelta

from src.risk_engine import compute_lupa_risk, compute_noa_risk


def test_lupa_dollars_at_risk_calculation():
    period = {
        'visits_completed': 2,
        'visits_scheduled_remaining': 1,
        'period_end': date.today() + timedelta(days=10),
        'start_of_care': date.today() - timedelta(days=3),
    }
    group = {
        'weight': 3.0,
        'lupa_threshold': 5,
        'avg_per_visit_rate': 165.0,
        'avg_full_payment': 2100.0 * 3.0,
    }
    risk = compute_lupa_risk(period, group)
    assert risk is not None
    assert risk.type == 'LUPA risk'
    assert risk.dollars_at_risk == round(2100.0 * 3.0 - 3 * 165.0, 2)


def test_noa_missing_after_five_days():
    period = {
        'start_of_care': date(2026, 1, 1),
        'noa_filed_date': None,
        'period_end': date(2026, 1, 30),
    }
    group = {'avg_full_payment': 2100.0, 'weight': 1.0, 'avg_per_visit_rate': 165.0}
    risk = compute_noa_risk(period, group)
    assert risk is not None
    assert risk.type == 'NOA risk'
    assert risk.dollars_at_risk == 2100.0


def test_noa_late_filing():
    period = {
        'start_of_care': date(2026, 1, 1),
        'noa_filed_date': date(2026, 1, 9),
        'period_end': date(2026, 1, 30),
    }
    group = {'avg_full_payment': 2100.0, 'weight': 1.0, 'avg_per_visit_rate': 165.0}
    risk = compute_noa_risk(period, group)
    assert risk is not None
    assert risk.type == 'NOA late'
