from __future__ import annotations
import argparse
from datetime import date

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from .config import settings
from .cms_client import CMSClient
from .fhir_generator import generate_fhir_dataset
from .fhir_ingestion import load_fhir_dir
from .models import Agency, CaseMixGroup, Period, RiskFlag, Base, PayerType, PeriodStatus
from .risk_engine import score_period
from .simulator import generate_open_periods, _normalize_group_snapshot


def build_engine():
    engine = create_engine(settings.db_url, future=True, pool_pre_ping=True)
    Base.metadata.create_all(engine)
    # Idempotent column migration for existing schemas
    with engine.connect() as conn:
        conn.execute(text(
            "ALTER TABLE agency "
            "ADD COLUMN IF NOT EXISTS total_dollar_exposure NUMERIC(18,2) NOT NULL DEFAULT 0"
        ))
        conn.execute(text(
            "ALTER TABLE risk_flag ADD COLUMN IF NOT EXISTS draft_text TEXT"
        ))
        conn.execute(text(
            "ALTER TABLE agency ADD COLUMN IF NOT EXISTS ccn VARCHAR(10)"
        ))
        conn.execute(text(
            "ALTER TABLE agency ADD COLUMN IF NOT EXISTS state VARCHAR(4)"
        ))
        conn.execute(text(
            "ALTER TABLE risk_flag ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'open'"
        ))
        conn.execute(text(
            "ALTER TABLE risk_flag ADD COLUMN IF NOT EXISTS resolved_at TIMESTAMP"
        ))
        conn.execute(text(
            "ALTER TABLE risk_flag ADD COLUMN IF NOT EXISTS resolution_note TEXT"
        ))
        conn.execute(text(
            "ALTER TABLE period ADD COLUMN IF NOT EXISTS patient_name VARCHAR(128)"
        ))
        conn.execute(text(
            "ALTER TABLE period ADD COLUMN IF NOT EXISTS primary_dx VARCHAR(256)"
        ))
        conn.commit()
    return engine


def persist_snapshot(engine, snapshot: dict, periods: list[dict], _risk_summary: list) -> Agency:
    totals = snapshot['agency_totals']
    SessionLocal = sessionmaker(bind=engine, future=True)
    with SessionLocal() as session:
        agency = session.query(Agency).filter_by(selector=snapshot['provider_selector']).first()

        display_name = snapshot.get('provider_name') or snapshot['provider_selector']
        if agency:
            # Delete in FK dependency order using raw SQL — no object loading, no cascade issues
            session.execute(
                text("DELETE FROM risk_flag WHERE period_id IN "
                     "(SELECT id FROM period WHERE agency_id = :aid)"),
                {"aid": agency.id},
            )
            session.execute(text("DELETE FROM period WHERE agency_id = :aid"), {"aid": agency.id})
            session.execute(text("DELETE FROM case_mix_group WHERE agency_id = :aid"), {"aid": agency.id})
            agency.name = display_name
            agency.ccn = snapshot.get('ccn') or None
            agency.state = snapshot.get('state') or None
            agency.total_episodes = totals['total_episodes']
            agency.lupa_episodes = totals['lupa_episodes']
            agency.lupa_rate = totals['lupa_rate']
            agency.avg_payment = totals['avg_payment']
            agency.total_dollar_exposure = totals['total_payment']
        else:
            agency = Agency(
                name=display_name,
                selector=snapshot['provider_selector'],
                ccn=snapshot.get('ccn') or None,
                state=snapshot.get('state') or None,
                total_episodes=totals['total_episodes'],
                lupa_episodes=totals['lupa_episodes'],
                lupa_rate=totals['lupa_rate'],
                avg_payment=totals['avg_payment'],
                total_dollar_exposure=totals['total_payment'],
            )
            session.add(agency)

        # Flush #1: ensures agency.id is populated for both new and existing rows
        session.flush()

        group_map: dict[str, CaseMixGroup] = {}
        for row in snapshot['case_mix_groups']:
            cmg = CaseMixGroup(
                agency_id=agency.id,
                code=row['code'],
                description=row.get('description', ''),
                weight=row.get('weight', 1.0),
                lupa_threshold=row.get('lupa_threshold', settings.default_lupa_threshold),
                avg_per_visit_rate=row.get('avg_per_visit_rate', settings.avg_per_visit_rate),
                avg_full_payment=row.get('avg_full_payment', settings.national_30day_base_rate),
            )
            session.add(cmg)
            group_map[row['code']] = cmg

        # Flush #2: populates cmg.id so periods can set case_mix_group_id
        session.flush()

        # Build all Period + RiskFlag objects without any per-row flush
        period_records: list[Period] = []
        for period in periods:
            record = Period(
                patient_id=period['patient_id'],
                patient_name=period.get('patient_name'),
                primary_dx=period.get('primary_dx'),
                agency_id=agency.id,
                case_mix_group_id=group_map[period['case_mix_group_code']].id,
                start_of_care=period['start_of_care'],
                period_start=period['period_start'],
                period_end=period['period_end'],
                visits_completed=period['visits_completed'],
                visits_scheduled_remaining=period['visits_scheduled_remaining'],
                payer_type=PayerType(period['payer_type']),
                noa_filed_date=period['noa_filed_date'],
                face_to_face_documented=period['face_to_face_documented'],
                plan_of_care_signed=period['plan_of_care_signed'],
                authorization_on_file=period['authorization_on_file'],
                status=PeriodStatus.OPEN,
            )
            for flag in period['risk_flags']:
                record.risk_flags.append(RiskFlag(
                    type=flag['type'],
                    dollars_at_risk=flag['dollars_at_risk'],
                    severity=flag['severity'],
                    days_remaining=flag['days_remaining'],
                    recommended_action=flag['recommended_action'],
                ))
            period_records.append(record)

        session.add_all(period_records)
        session.commit()
        return agency


def render_report(snapshot: dict, periods: list[dict]) -> str:
    totals = snapshot['agency_totals']
    lines: list[str] = [
        f"Agency: {snapshot['provider_selector']}",
        f"CMS CY2023  |  ~{totals['total_episodes']:,} 30-day PDGM periods"
        f"  |  ~${totals['total_payment']/1e9:.2f}B total Medicare HH payment",
        f"  Period-level realized LUPA rate: {totals['lupa_rate']:.1%}"
        f"  (beneficiary-level rate is higher, ~18%, MedPAC 2024)",
        f"  LUPA dollar exposure: ~${totals['lupa_dollar_exposure']/1e6:.0f}M/yr"
        f"  ({totals['lupa_episodes']:,} LUPA periods x"
        f" ~${totals['non_lupa_avg']:,.0f} foregone vs ~${settings.est_lupa_payment:.0f} est. LUPA payment;"
        f" TODO: refine est_lupa_payment from CY2026 PDGM per-visit rates)",
        "",
    ]

    flag_counts: dict[str, int] = {}
    total_risk = 0.0
    for period in periods:
        for flag in period['risk_flags']:
            flag_counts[flag['type']] = flag_counts.get(flag['type'], 0) + 1
            total_risk += flag['dollars_at_risk']

    lines += [
        "Portfolio summary:",
        f"  Total revenue at risk in open book: ${total_risk:,.2f}",
        f"  Open periods simulated: {len(periods)}",
        f"  Periods with flags:    {sum(1 for p in periods if p['risk_flags'])}",
    ]
    for kind, count in sorted(flag_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"    {kind}: {count}")

    lines += ["", "Top at-risk periods:"]
    top_periods = sorted(
        [p for p in periods if p['risk_flags']],
        key=lambda p: sum(f['dollars_at_risk'] for f in p['risk_flags']),
        reverse=True,
    )[:8]

    for period in top_periods:
        grp = next((g for g in snapshot['case_mix_groups'] if g['code'] == period['case_mix_group_code']), {})
        threshold = grp.get('lupa_threshold', settings.default_lupa_threshold)
        projected = period['visits_completed'] + period['visits_scheduled_remaining']
        visits_needed = max(0, threshold - projected)
        days_remaining = max(0, (period['period_end'] - date.today()).days)
        period_dollars = sum(f['dollars_at_risk'] for f in period['risk_flags'])
        lines.append(
            f"\n  {period['patient_id']} | group {period['case_mix_group_code']} | "
            f"${period_dollars:,.2f} at risk | {days_remaining}d left | "
            f"visits needed: {visits_needed}"
        )
        for flag in period['risk_flags']:
            lines.append(f"    [{flag['severity'].upper()}] {flag['type']}: ${flag['dollars_at_risk']:,.2f}")
            lines.append(f"      -> {flag['recommended_action']}")

    return "\n".join(lines)


def _seed_one(engine, client: CMSClient, selector: str, periods_override: int | None = None) -> None:
    snapshot = client.fetch_snapshot(selector)
    raw_groups = [g.__dict__ for g in snapshot.case_mix_groups]
    total_payment = snapshot.avg_payment * snapshot.total_episodes
    non_lupa_eps  = snapshot.total_episodes - snapshot.lupa_episodes
    non_lupa_avg  = total_payment / max(1, non_lupa_eps)
    lupa_dollar_exposure = snapshot.lupa_episodes * (non_lupa_avg - settings.est_lupa_payment)
    agency_totals = {
        'total_episodes': snapshot.total_episodes,
        'lupa_episodes': snapshot.lupa_episodes,
        'lupa_rate': snapshot.lupa_rate,
        'avg_payment': snapshot.avg_payment,
        'total_payment': total_payment,
        'non_lupa_avg': non_lupa_avg,
        'lupa_dollar_exposure': lupa_dollar_exposure,
        'group_count': len(raw_groups),
    }
    normalized_groups = [_normalize_group_snapshot(g) for g in raw_groups[:20]]
    report_context = {
        'provider_selector': snapshot.provider_selector,
        'provider_name': snapshot.provider_name,
        'ccn': snapshot.ccn,
        'state': snapshot.state,
        'agency_totals': agency_totals,
        'case_mix_groups': normalized_groups,
    }
    periods = [p.__dict__ for p in generate_open_periods(report_context, count=periods_override)]
    case_mix_map = {g['code']: g for g in normalized_groups}
    for period in periods:
        group = case_mix_map.get(period['case_mix_group_code'], {})
        period['risk_flags'] = [f.to_dict() for f in score_period(period, group)]
    persist_snapshot(engine, report_context, periods, [])
    flagged = sum(1 for p in periods if p['risk_flags'])
    total_risk = sum(f['dollars_at_risk'] for p in periods for f in p['risk_flags'])
    print(f"  {snapshot.provider_name or selector} ({snapshot.state}) — "
          f"{len(periods)} periods, {flagged} flagged, ${total_risk:,.0f} at risk")


def _seed_fhir_patients(engine, n_patients: int = 20) -> None:
    """Generate FHIR patient bundles and seed them into existing agencies."""
    from pathlib import Path
    from random import Random

    fhir_dir = Path('data/fhir_patients')
    print(f'Generating {n_patients} FHIR patient bundles...')
    generate_fhir_dataset(n_patients=n_patients, output_dir=fhir_dir, seed=settings.random_seed)

    print('Parsing FHIR bundles...')
    period_dicts = load_fhir_dir(fhir_dir)
    if not period_dicts:
        print('No valid FHIR bundles found.')
        return

    SessionLocal = sessionmaker(bind=engine, future=True)
    rng = Random(settings.random_seed)

    with SessionLocal() as session:
        agencies = session.query(Agency).all()
        if not agencies:
            print('No agencies in DB — run --top 5 first to seed agencies.')
            return

        for period in period_dicts:
            agency = rng.choice(agencies)
            cmgs   = [c for c in session.query(CaseMixGroup)
                      .filter(CaseMixGroup.agency_id == agency.id).all()]
            if not cmgs:
                continue
            cmg = rng.choice(cmgs)

            record = Period(
                patient_id=period['patient_id'],
                patient_name=period.get('patient_name'),
                primary_dx=period.get('primary_dx'),
                agency_id=agency.id,
                case_mix_group_id=cmg.id,
                start_of_care=period['start_of_care'],
                period_start=period['period_start'],
                period_end=period['period_end'],
                visits_completed=period['visits_completed'],
                visits_scheduled_remaining=period['visits_scheduled_remaining'],
                payer_type=PayerType(period['payer_type']),
                noa_filed_date=period['noa_filed_date'],
                face_to_face_documented=period['face_to_face_documented'],
                plan_of_care_signed=period['plan_of_care_signed'],
                authorization_on_file=period['authorization_on_file'],
                status=PeriodStatus.OPEN,
            )
            group_dict = {
                'lupa_threshold': cmg.lupa_threshold,
                'avg_full_payment': float(cmg.avg_full_payment),
                'avg_per_visit_rate': float(cmg.avg_per_visit_rate),
            }
            period_plain = {
                'patient_id': period['patient_id'],
                'case_mix_group_code': cmg.code,
                'start_of_care': period['start_of_care'],
                'period_start': period['period_start'],
                'period_end': period['period_end'],
                'visits_completed': period['visits_completed'],
                'visits_scheduled_remaining': period['visits_scheduled_remaining'],
                'payer_type': period['payer_type'],
                'noa_filed_date': period['noa_filed_date'],
                'face_to_face_documented': period['face_to_face_documented'],
                'plan_of_care_signed': period['plan_of_care_signed'],
                'authorization_on_file': period['authorization_on_file'],
            }
            for flag in score_period(period_plain, group_dict):
                record.risk_flags.append(RiskFlag(
                    type=flag.type,
                    dollars_at_risk=flag.dollars_at_risk,
                    severity=flag.severity,
                    days_remaining=flag.days_remaining,
                    recommended_action=flag.recommended_action,
                ))
            session.add(record)

        session.commit()
    flagged = sum(1 for p in period_dicts if p.get('risk_flags') is not None)
    print(f'Seeded {len(period_dicts)} FHIR patients across {len(agencies)} agencies.')


def main() -> None:
    parser = argparse.ArgumentParser(description='Periscope Phase 1 revenue-at-risk CLI')
    parser.add_argument('--agency-ccn', dest='agency_ccn')
    parser.add_argument('--agency-name', dest='agency_name')
    parser.add_argument('--state', dest='state')
    parser.add_argument('--snapshot-only', dest='snapshot_only', action='store_true')
    parser.add_argument('--top', dest='top', type=int, default=0,
                        help='Seed the top N agencies by Medicare episode volume')
    parser.add_argument('--periods-per-agency', dest='periods_per_agency', type=int, default=None)
    parser.add_argument('--fhir', dest='fhir', type=int, default=0,
                        help='Generate N FHIR patients and seed them into existing agencies')
    args = parser.parse_args()

    client = CMSClient()
    engine = build_engine()

    if args.fhir:
        _seed_fhir_patients(engine, n_patients=args.fhir)
        return

    if args.top:
        print(f"Fetching top {args.top} agencies from CMS...")
        snapshots = client.fetch_top_agencies(n=args.top)
        print(f"Seeding {len(snapshots)} agencies:")
        for snap in snapshots:
            _seed_one(engine, client, snap.provider_selector, periods_override=args.periods_per_agency)
        print("Done.")
        return

    selector = settings.agency_selector
    if args.agency_ccn:
        selector = f'CCN:{args.agency_ccn}'
    elif args.agency_name:
        selector = f'NAME:{args.agency_name}'
    elif args.state:
        selector = f'STATE:{args.state}'

    snapshot = client.fetch_snapshot(selector)

    if args.snapshot_only:
        total_payment = snapshot.avg_payment * snapshot.total_episodes
        non_lupa_eps = snapshot.total_episodes - snapshot.lupa_episodes
        non_lupa_avg = total_payment / max(1, non_lupa_eps)
        lupa_exposure = snapshot.lupa_episodes * (non_lupa_avg - settings.est_lupa_payment)
        print(f"Selector:           {selector}")
        print(f"Total periods (CMS): {snapshot.total_episodes:,}")
        print(f"LUPA rate:           {snapshot.lupa_rate:.2%}  (period-level, CY2023)")
        print(f"Total payment:       ${total_payment:,.0f}")
        print(f"LUPA exposure:       ${lupa_exposure:,.0f}")
        return

    _seed_one(engine, client, selector, periods_override=args.periods_per_agency)


if __name__ == '__main__':
    main()
