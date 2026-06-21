"""
FHIR R4 patient bundle generator for home health scenarios.
Produces valid FHIR R4 Bundles covering the 10 most common Medicare HH admissions.
Same schema accepted by real EMR FHIR endpoints (MatrixCare, WellSky, Netsmart).
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from random import Random
from typing import Any


# ---------------------------------------------------------------------------
# Demographics pools
# ---------------------------------------------------------------------------

FIRST_NAMES_F = ['Margaret', 'Dorothy', 'Helen', 'Ruth', 'Joan',
                  'Barbara', 'Patricia', 'Carol', 'Sandra', 'Betty',
                  'Gloria', 'Shirley', 'Norma', 'Alice', 'Phyllis']
FIRST_NAMES_M = ['James', 'Robert', 'William', 'Richard', 'Charles',
                  'Thomas', 'Donald', 'Kenneth', 'Harold', 'Walter',
                  'Arthur', 'Raymond', 'Gerald', 'Frank', 'Lawrence']
LAST_NAMES = ['Smith', 'Johnson', 'Williams', 'Brown', 'Jones',
              'Garcia', 'Miller', 'Davis', 'Martinez', 'Wilson',
              'Anderson', 'Taylor', 'Thomas', 'Moore', 'Jackson',
              'White', 'Harris', 'Martin', 'Thompson', 'Robinson']

STATES = ['CA', 'TX', 'FL', 'NY', 'PA', 'OH', 'IL', 'GA', 'NC', 'AL']


# ---------------------------------------------------------------------------
# Clinical scenarios
# ---------------------------------------------------------------------------

@dataclass
class HHScenario:
    name: str
    icd10_code: str
    icd10_display: str
    primary_dx_label: str
    sn_visits: int
    pt_visits: int
    ot_visits: int
    st_visits: int
    lupa_threshold: int
    noa_lag_days: int | None        # None = NOA not filed
    plan_of_care_signed: bool
    face_to_face_documented: bool
    authorization_on_file: bool
    payer: str                      # 'Medicare FFS' or 'Medicare Advantage'


SCENARIOS: list[HHScenario] = [
    HHScenario(
        name='Post-THA Right Hip',
        icd10_code='Z96.641', icd10_display='Presence of right artificial hip joint',
        primary_dx_label='Post-THA · Right Hip',
        sn_visits=4, pt_visits=10, ot_visits=3, st_visits=0,
        lupa_threshold=6, noa_lag_days=3,
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name='Post-TKA Left Knee',
        icd10_code='Z96.652', icd10_display='Presence of left artificial knee joint',
        primary_dx_label='Post-TKA · Left Knee',
        sn_visits=3, pt_visits=12, ot_visits=2, st_visits=0,
        lupa_threshold=6, noa_lag_days=7,  # late NOA → flag
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name='CVA Hemiplegia',
        icd10_code='I69.354',
        icd10_display='Hemiplegia following cerebral infarction affecting left non-dominant side',
        primary_dx_label='Stroke Recovery · Left Hemiplegia',
        sn_visits=6, pt_visits=8, ot_visits=6, st_visits=4,
        lupa_threshold=6, noa_lag_days=4,
        plan_of_care_signed=True, face_to_face_documented=False,  # F2F missing → flag
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name='Systolic Heart Failure',
        icd10_code='I50.20', icd10_display='Unspecified systolic (congestive) heart failure',
        primary_dx_label='Systolic Heart Failure',
        sn_visits=8, pt_visits=0, ot_visits=0, st_visits=0,
        lupa_threshold=2, noa_lag_days=3,
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=False,  # auth missing → flag
        payer='Medicare Advantage',
    ),
    HHScenario(
        name='COPD Exacerbation',
        icd10_code='J44.1', icd10_display='COPD with acute exacerbation',
        primary_dx_label='COPD Exacerbation',
        sn_visits=9, pt_visits=2, ot_visits=0, st_visits=0,
        lupa_threshold=2, noa_lag_days=None,  # NOA not filed → flag
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=True, payer='Medicare Advantage',
    ),
    HHScenario(
        name='Diabetic Foot Ulcer',
        icd10_code='E11.621', icd10_display='Type 2 diabetes mellitus with foot ulcer',
        primary_dx_label='Type 2 DM · Foot Ulcer',
        sn_visits=10, pt_visits=0, ot_visits=0, st_visits=0,
        lupa_threshold=2, noa_lag_days=8,  # late NOA → flag
        plan_of_care_signed=False,  # POC missing → flag
        face_to_face_documented=True, authorization_on_file=True,
        payer='Medicare FFS',
    ),
    HHScenario(
        name='Pressure Injury Stage III',
        icd10_code='L89.314',
        icd10_display='Pressure ulcer of right contiguous site of back, buttock and hip, stage 3',
        primary_dx_label='Pressure Injury Stage III · Sacrum',
        sn_visits=12, pt_visits=0, ot_visits=1, st_visits=0,
        lupa_threshold=2, noa_lag_days=2,
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name="Parkinson's Disease",
        icd10_code='G20', icd10_display="Parkinson's disease",
        primary_dx_label="Parkinson's Disease · Gait/Balance",
        sn_visits=4, pt_visits=8, ot_visits=4, st_visits=2,
        lupa_threshold=6, noa_lag_days=3,
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name='Hip Fracture',
        icd10_code='S72.001A',
        icd10_display='Fracture of unspecified part of neck of right femur, initial encounter',
        primary_dx_label='Hip Fracture · Right Femoral Neck',
        sn_visits=5, pt_visits=10, ot_visits=3, st_visits=0,
        lupa_threshold=5, noa_lag_days=None,  # NOA not filed → flag
        plan_of_care_signed=True, face_to_face_documented=False,  # F2F missing → flag
        authorization_on_file=True, payer='Medicare FFS',
    ),
    HHScenario(
        name="Alzheimer's with Falls",
        icd10_code='G30.9', icd10_display="Alzheimer's disease, unspecified",
        primary_dx_label="Alzheimer's · Fall Prevention",
        sn_visits=4, pt_visits=6, ot_visits=4, st_visits=0,
        lupa_threshold=4, noa_lag_days=4,
        plan_of_care_signed=True, face_to_face_documented=True,
        authorization_on_file=False,  # auth missing → flag
        payer='Medicare Advantage',
    ),
]


# ---------------------------------------------------------------------------
# Bundle builder
# ---------------------------------------------------------------------------

def _uid() -> str:
    return str(uuid.uuid4())


def build_patient_bundle(
    scenario: HHScenario,
    patient_name: str,
    gender: str,
    birth_year: int,
    episode_start: date,
    visits_completed_pct: float,
    state: str,
    rng: Random,
) -> dict[str, Any]:
    patient_id  = _uid()
    eoc_id      = _uid()
    episode_end = episode_start + timedelta(days=29)
    soc_date    = episode_start

    noa_filed: date | None = None
    if scenario.noa_lag_days is not None:
        noa_filed = soc_date + timedelta(days=scenario.noa_lag_days)

    total_visits = scenario.sn_visits + scenario.pt_visits + scenario.ot_visits + scenario.st_visits
    visits_done  = max(1, int(total_visits * visits_completed_pct))
    visits_sched = total_visits - visits_done

    days_elapsed = (date.today() - episode_start).days

    # Build discipline list
    disciplines: list[tuple[str, str]] = (
        [('SN', 'Skilled Nursing Visit')] * scenario.sn_visits
        + [('PT', 'Physical Therapy')] * scenario.pt_visits
        + [('OT', 'Occupational Therapy')] * scenario.ot_visits
        + [('ST', 'Speech Therapy')] * scenario.st_visits
    )
    rng.shuffle(disciplines)
    completed = disciplines[:visits_done]
    planned   = disciplines[visits_done:]

    # Spread completed visits over elapsed days
    spread: list[date] = []
    if days_elapsed > 0 and completed:
        for _ in completed:
            d = rng.randint(0, max(0, days_elapsed - 1))
            spread.append(episode_start + timedelta(days=d))
        spread.sort()

    entries: list[dict] = []

    # Patient
    name_parts = patient_name.split()
    entries.append({'resource': {
        'resourceType': 'Patient',
        'id': patient_id,
        'name': [{'use': 'official',
                  'family': name_parts[-1],
                  'given': name_parts[:-1] or [name_parts[0]]}],
        'gender': gender,
        'birthDate': f'{birth_year}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}',
        'address': [{'use': 'home', 'state': state}],
    }})

    # Coverage
    payor_display = 'Medicare Advantage' if scenario.payer == 'Medicare Advantage' else 'Medicare Fee-for-Service'
    entries.append({'resource': {
        'resourceType': 'Coverage',
        'id': _uid(),
        'status': 'active',
        'beneficiary': {'reference': f'Patient/{patient_id}'},
        'payor': [{'display': payor_display}],
    }})

    # EpisodeOfCare
    entries.append({'resource': {
        'resourceType': 'EpisodeOfCare',
        'id': eoc_id,
        'status': 'active',
        'type': [{'coding': [{'system': 'http://snomed.info/sct',
                               'code': '305284002',
                               'display': 'Admission to home nursing care'}]}],
        'patient': {'reference': f'Patient/{patient_id}'},
        'period': {'start': episode_start.isoformat(), 'end': episode_end.isoformat()},
        'extension': [{'url': 'http://periscope.io/fhir/ext/start-of-care',
                       'valueDate': soc_date.isoformat()}],
    }})

    # Primary condition
    entries.append({'resource': {
        'resourceType': 'Condition',
        'id': _uid(),
        'clinicalStatus': {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-clinical',
                                        'code': 'active'}]},
        'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/condition-category',
                                   'code': 'encounter-diagnosis'}]}],
        'code': {'coding': [{'system': 'http://hl7.org/fhir/sid/icd-10-cm',
                              'code': scenario.icd10_code,
                              'display': scenario.icd10_display}],
                 'text': scenario.icd10_display},
        'subject': {'reference': f'Patient/{patient_id}'},
        'extension': [{'url': 'http://periscope.io/fhir/ext/primary-dx-label',
                       'valueString': scenario.primary_dx_label}],
    }})

    # Completed visits
    for i, (disc_code, disc_display) in enumerate(completed):
        vdate = spread[i] if i < len(spread) else episode_start
        entries.append({'resource': {
            'resourceType': 'Encounter', 'id': _uid(), 'status': 'finished',
            'class': {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode',
                      'code': 'HH', 'display': 'home health'},
            'type': [{'text': disc_display}],
            'subject': {'reference': f'Patient/{patient_id}'},
            'episodeOfCare': [{'reference': f'EpisodeOfCare/{eoc_id}'}],
            'period': {'start': f'{vdate.isoformat()}T10:00:00',
                       'end':   f'{vdate.isoformat()}T11:00:00'},
            'extension': [{'url': 'http://periscope.io/fhir/ext/discipline',
                           'valueCode': disc_code}],
        }})

    # Planned visits
    for i, (disc_code, disc_display) in enumerate(planned):
        fdate = min(date.today() + timedelta(days=i * 2 + 2), episode_end - timedelta(days=1))
        entries.append({'resource': {
            'resourceType': 'Encounter', 'id': _uid(), 'status': 'planned',
            'class': {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode',
                      'code': 'HH', 'display': 'home health'},
            'type': [{'text': disc_display}],
            'subject': {'reference': f'Patient/{patient_id}'},
            'episodeOfCare': [{'reference': f'EpisodeOfCare/{eoc_id}'}],
            'period': {'start': f'{fdate.isoformat()}T10:00:00',
                       'end':   f'{fdate.isoformat()}T11:00:00'},
        }})

    # NOA
    if noa_filed:
        entries.append({'resource': {
            'resourceType': 'DocumentReference', 'id': _uid(), 'status': 'current',
            'type': {'text': 'Notice of Admission'},
            'subject': {'reference': f'Patient/{patient_id}'},
            'date': f'{noa_filed.isoformat()}T09:00:00Z',
            'extension': [{'url': 'http://periscope.io/fhir/ext/doc-type', 'valueCode': 'NOA'},
                          {'url': 'http://periscope.io/fhir/ext/soc-date', 'valueDate': soc_date.isoformat()}],
        }})

    # CarePlan
    entries.append({'resource': {
        'resourceType': 'CarePlan', 'id': _uid(),
        'status': 'active', 'intent': 'plan',
        'subject': {'reference': f'Patient/{patient_id}'},
        'period': {'start': episode_start.isoformat()},
        'extension': [{'url': 'http://periscope.io/fhir/ext/signed',
                       'valueBoolean': scenario.plan_of_care_signed}],
    }})

    # Face-to-face
    entries.append({'resource': {
        'resourceType': 'DocumentReference', 'id': _uid(), 'status': 'current',
        'type': {'text': 'Face-to-Face Encounter'},
        'subject': {'reference': f'Patient/{patient_id}'},
        'extension': [{'url': 'http://periscope.io/fhir/ext/doc-type', 'valueCode': 'FACE_TO_FACE'},
                      {'url': 'http://periscope.io/fhir/ext/documented',
                       'valueBoolean': scenario.face_to_face_documented}],
    }})

    # Authorization
    entries.append({'resource': {
        'resourceType': 'DocumentReference', 'id': _uid(), 'status': 'current',
        'type': {'text': 'Prior Authorization'},
        'subject': {'reference': f'Patient/{patient_id}'},
        'extension': [{'url': 'http://periscope.io/fhir/ext/doc-type', 'valueCode': 'AUTHORIZATION'},
                      {'url': 'http://periscope.io/fhir/ext/on-file',
                       'valueBoolean': scenario.authorization_on_file}],
    }})

    return {
        'resourceType': 'Bundle',
        'type': 'collection',
        'id': _uid(),
        'meta': {'source': f'Periscope FHIR Generator | {scenario.name}'},
        'entry': entries,
    }


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def generate_fhir_dataset(
    n_patients: int = 20,
    output_dir: Path = Path('data/fhir_patients'),
    seed: int = 2026,
) -> list[Path]:
    rng = Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []

    for i in range(n_patients):
        scenario   = SCENARIOS[i % len(SCENARIOS)]
        gender     = rng.choice(['female', 'male'])
        first      = rng.choice(FIRST_NAMES_F if gender == 'female' else FIRST_NAMES_M)
        last       = rng.choice(LAST_NAMES)
        birth_year = rng.randint(1938, 1958)
        days_ago   = rng.randint(5, 25)
        ep_start   = date.today() - timedelta(days=days_ago)
        pct        = min((days_ago / 30.0) * rng.uniform(0.65, 1.05), 0.92)
        state      = rng.choice(STATES)

        bundle = build_patient_bundle(
            scenario=scenario,
            patient_name=f'{first} {last}',
            gender=gender,
            birth_year=birth_year,
            episode_start=ep_start,
            visits_completed_pct=pct,
            state=state,
            rng=rng,
        )
        fname = output_dir / f'patient_{i+1:03d}_{first.lower()}_{last.lower()}.json'
        fname.write_text(json.dumps(bundle, indent=2), encoding='utf-8')
        files.append(fname)
        print(f'  {first} {last} ({gender[0].upper()}, {birth_year}) — {scenario.primary_dx_label}')

    return files


if __name__ == '__main__':
    print('Generating FHIR patient dataset...')
    files = generate_fhir_dataset(n_patients=20)
    print(f'\nDone. {len(files)} bundles written to data/fhir_patients/')
