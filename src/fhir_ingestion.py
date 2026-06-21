"""
FHIR R4 ingestion layer.
Parses patient Bundles (from fhir_generator.py or a real EMR FHIR endpoint)
and converts them to the Period dict format consumed by persist_snapshot().
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from .models import PayerType


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ext(resource: dict, url_suffix: str) -> Any | None:
    for ext in resource.get('extension', []):
        if ext.get('url', '').endswith(url_suffix):
            for key, val in ext.items():
                if key.startswith('value'):
                    return val
    return None


def _resources(bundle: dict, rtype: str) -> list[dict]:
    return [e['resource'] for e in bundle.get('entry', [])
            if e.get('resource', {}).get('resourceType') == rtype]


def _date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Core parser
# ---------------------------------------------------------------------------

def parse_bundle(bundle: dict) -> dict | None:
    """
    Convert a FHIR R4 Bundle to a Period dict.
    Returns None if the bundle has no active home health EpisodeOfCare.
    """
    patients  = _resources(bundle, 'Patient')
    episodes  = _resources(bundle, 'EpisodeOfCare')
    conditions = _resources(bundle, 'Condition')
    encounters = _resources(bundle, 'Encounter')
    coverages  = _resources(bundle, 'Coverage')
    care_plans = _resources(bundle, 'CarePlan')
    doc_refs   = _resources(bundle, 'DocumentReference')

    if not patients or not episodes:
        return None

    patient = patients[0]
    episode = episodes[0]

    # -- Patient name ---------------------------------------------------------
    patient_name: str | None = None
    for n in patient.get('name', []):
        given  = ' '.join(n.get('given', []))
        family = n.get('family', '')
        patient_name = f'{given} {family}'.strip() or None
        break

    # -- Episode dates --------------------------------------------------------
    ep_period   = episode.get('period', {})
    ep_start    = _date(ep_period.get('start'))
    ep_end      = _date(ep_period.get('end'))
    if not ep_start or not ep_end:
        return None

    soc_raw     = _ext(episode, 'start-of-care')
    start_of_care = _date(str(soc_raw)) if soc_raw else ep_start

    # -- Primary diagnosis ----------------------------------------------------
    primary_dx: str | None = None
    icd10_code: str | None = None
    for cond in conditions:
        for coding in cond.get('code', {}).get('coding', []):
            if 'icd-10' in coding.get('system', '').lower():
                icd10_code = coding.get('code')
                label = _ext(cond, 'primary-dx-label')
                display = coding.get('display', icd10_code)
                primary_dx = f'{label or display} ({icd10_code})'
                break
        if primary_dx:
            break

    # -- Visits ---------------------------------------------------------------
    eoc_ref = f"EpisodeOfCare/{episode.get('id', '')}"
    hh = [e for e in encounters
          if any(r.get('reference') == eoc_ref for r in e.get('episodeOfCare', []))
          or e.get('class', {}).get('code') == 'HH']
    visits_completed  = sum(1 for e in hh if e.get('status') == 'finished')
    visits_scheduled  = sum(1 for e in hh if e.get('status') == 'planned')

    # -- Payer ----------------------------------------------------------------
    payer_type = PayerType.MEDICARE_FFS
    for cov in coverages:
        for payor in cov.get('payor', []):
            if 'advantage' in payor.get('display', '').lower():
                payer_type = PayerType.MEDICARE_ADVANTAGE
                break

    # -- NOA ------------------------------------------------------------------
    noa_filed_date: date | None = None
    for doc in doc_refs:
        if str(_ext(doc, 'doc-type') or '').upper() == 'NOA':
            noa_filed_date = _date(doc.get('date'))
            break

    # -- Plan of care ---------------------------------------------------------
    plan_of_care_signed = False
    for cp in care_plans:
        signed = _ext(cp, 'signed')
        if signed is True or signed == 'true':
            plan_of_care_signed = True

    # -- Face-to-face ---------------------------------------------------------
    face_to_face_documented = False
    for doc in doc_refs:
        if str(_ext(doc, 'doc-type') or '').upper() == 'FACE_TO_FACE':
            val = _ext(doc, 'documented')
            face_to_face_documented = val is True or val == 'true'
            break

    # -- Authorization --------------------------------------------------------
    authorization_on_file = False
    for doc in doc_refs:
        if str(_ext(doc, 'doc-type') or '').upper() == 'AUTHORIZATION':
            val = _ext(doc, 'on-file')
            authorization_on_file = val is True or val == 'true'
            break

    return {
        'patient_id':               patient_name or f'PT-{patient.get("id","")[:8].upper()}',
        'patient_name':             patient_name,
        'primary_dx':               primary_dx,
        'start_of_care':            start_of_care,
        'period_start':             ep_start,
        'period_end':               ep_end,
        'visits_completed':         visits_completed,
        'visits_scheduled_remaining': visits_scheduled,
        'payer_type':               payer_type.value,
        'noa_filed_date':           noa_filed_date,
        'face_to_face_documented':  face_to_face_documented,
        'plan_of_care_signed':      plan_of_care_signed,
        'authorization_on_file':    authorization_on_file,
        'risk_flags':               [],   # filled by risk_engine after ingestion
    }


def load_fhir_dir(directory: Path) -> list[dict]:
    """Load all *.json FHIR bundles from a directory."""
    results: list[dict] = []
    for f in sorted(directory.glob('*.json')):
        try:
            bundle = json.loads(f.read_text(encoding='utf-8'))
            parsed = parse_bundle(bundle)
            if parsed:
                results.append(parsed)
        except Exception as e:
            print(f'  Warning: skipped {f.name}: {e}')
    return results
