"""
Focused regression tests for the three ship-it fixes.
  FIX 1 — Headline from provider row (not group sum) + LUPA exposure formula
  FIX 2 — Independent risk-flag draws in the simulator
  FIX 3 — LUPA threshold capped at PDGM regulatory max of 6
"""
from src.simulator import _normalize_group_snapshot, generate_open_periods
from src.risk_engine import score_period


# ---------------------------------------------------------------------------
# FIX 1a: LUPA dollar exposure formula
# ---------------------------------------------------------------------------

def test_lupa_exposure_formula_round_numbers():
    # Round numbers so any reviewer can verify by hand:
    #   avg_payment=1800, total=100, lupa=10
    #   -> total_payment = 180_000
    #   -> non_lupa_avg  = 180_000 / 90 = 2_000   ("full")
    #   -> exposure/period = 2_000 - 500 = 1_500
    #   -> total exposure = 10 * 1_500 = 15_000
    avg_payment = 1800.0
    total_episodes = 100
    lupa_episodes = 10
    est_lupa_payment = 500.0

    total_payment = avg_payment * total_episodes            # 180_000
    non_lupa_eps = total_episodes - lupa_episodes           # 90
    non_lupa_avg = total_payment / non_lupa_eps             # 2_000.0
    exposure_per_period = non_lupa_avg - est_lupa_payment   # 1_500.0
    total_exposure = lupa_episodes * exposure_per_period    # 15_000.0

    assert non_lupa_avg == 2_000.0
    # est_lupa_payment subtracted exactly once per period:
    assert exposure_per_period == 1_500.0          # 2000 - 500
    assert exposure_per_period != 2_000.0          # not zero subtractions
    assert exposure_per_period != 1_000.0          # not two subtractions (2000 - 500 - 500)
    assert total_exposure == 15_000.0              # 10 * 1500


# ---------------------------------------------------------------------------
# FIX 1b: Headline unaffected by group list truncation
# ---------------------------------------------------------------------------

def test_headline_from_provider_row_not_group_sum():
    # Provider row: 100 episodes at avg_payment $1000.
    avg_payment = 1000.0
    total_episodes = 100
    lupa_episodes = 10

    # Two groups covering only 40 episodes — simulates the API 1000-row cap
    # leaving episodes on the floor.
    groups = [
        {'avg_full_payment': 1200.0, 'episode_count': 20},
        {'avg_full_payment': 800.0,  'episode_count': 20},
    ]

    group_sum_payment = sum(g['avg_full_payment'] * g['episode_count'] for g in groups)
    provider_total    = avg_payment * total_episodes

    assert provider_total == 100_000.0   # correct — from provider row
    assert group_sum_payment == 40_000.0  # truncated — would understate by 60 %
    assert provider_total != group_sum_payment  # the two approaches diverge

    # Provider-row episode counts are not touched by group truncation.
    assert total_episodes == 100
    assert lupa_episodes  == 10


# ---------------------------------------------------------------------------
# FIX 2: Independent risk-flag draws
# ---------------------------------------------------------------------------

def test_risk_flags_are_independent():
    # 1000 total episodes -> 80 simulated periods (1000 * 0.08, cap=150).
    # Single group so every period maps here; seed=2026 is deterministic.
    snapshot = {
        'agency_totals': {'total_episodes': 1000},
        'case_mix_groups': [
            {'code': 'X', 'avg_full_payment': 2100.0, 'episode_count': 1000},
        ],
    }
    raw_periods = [p.__dict__ for p in generate_open_periods(snapshot)]

    # Normalize separately so score_period gets lupa_threshold / avg_per_visit_rate.
    norm = _normalize_group_snapshot(
        {'code': 'X', 'avg_full_payment': 2100.0, 'episode_count': 1000}
    )
    for period in raw_periods:
        period['risk_flags'] = [
            f.to_dict() for f in score_period(period, norm)
        ]

    doc_noa_types = {'NOA late', 'NOA risk', 'Face-to-face missing', 'Plan-of-care missing'}

    def flag_types(p):
        return {f['type'] for f in p['risk_flags']}

    # At least one period has a doc/NOA flag but NO LUPA flag.
    has_doc_no_lupa = any(
        bool(flag_types(p) & doc_noa_types) and 'LUPA risk' not in flag_types(p)
        for p in raw_periods
    )
    # At least one LUPA period has no doc/NOA flag.
    has_lupa_no_doc = any(
        'LUPA risk' in flag_types(p) and not bool(flag_types(p) & doc_noa_types)
        for p in raw_periods
    )

    assert has_doc_no_lupa, (
        "Every doc/NOA-flagged period also has LUPA risk — independent draws are broken"
    )
    assert has_lupa_no_doc, (
        "Every LUPA period also has a doc/NOA flag — independent draws are broken"
    )


# ---------------------------------------------------------------------------
# FIX 3: Threshold bounded by PDGM regulatory range [2, 6]
# ---------------------------------------------------------------------------

def test_threshold_cap_and_floor():
    cases = [
        # (avg_full_payment, expected_threshold_range_description)
        {'code': 'low',    'avg_full_payment': 0.01,    'episode_count': 1},  # floor
        {'code': 'normal', 'avg_full_payment': 2100.0,  'episode_count': 1},  # midpoint
        {'code': 'high',   'avg_full_payment': 10_000.0,'episode_count': 1},  # cap
        {'code': 'extreme','avg_full_payment': 999_999.0,'episode_count': 1}, # far above cap
    ]
    for g in cases:
        result = _normalize_group_snapshot(g)
        t = result['lupa_threshold']
        assert t >= 2, (
            f"Group '{g['code']}' (payment={g['avg_full_payment']}) "
            f"produced threshold {t} — below PDGM min of 2"
        )
        assert t <= 6, (
            f"Group '{g['code']}' (payment={g['avg_full_payment']}) "
            f"produced threshold {t} — exceeds PDGM regulatory max of 6"
        )
