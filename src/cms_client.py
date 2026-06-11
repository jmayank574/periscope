from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import httpx

from .config import settings


@dataclass
class CaseMixGroupSnapshot:
    code: str
    description: str
    avg_full_payment: float
    episode_count: int


@dataclass
class AgencySnapshot:
    provider_selector: str
    total_episodes: int
    lupa_episodes: int
    lupa_rate: float
    avg_payment: float
    case_mix_groups: List[CaseMixGroupSnapshot]
    snapshot_time: str
    provider_name: str = ''
    ccn: str = ''
    state: str = ''


# The CMS data-api/v1/dataset endpoint ignores all query parameters (filters,
# $where, $order, $limit, $offset) and returns the full dataset (~6500 rows).
# All filtering is done in Python against a locally-cached copy.
_CATEGORY_NATION   = 'NATION'
_CATEGORY_STATE    = 'STATE'
_CATEGORY_PROVIDER = 'PROVIDER'


class CMSClient:
    def __init__(self, snapshot_path: Path = settings.cms_snapshot_path):
        self.snapshot_path = snapshot_path
        self._metadata: Optional[List[Dict[str, Any]]] = None
        self._client = httpx.Client(timeout=60.0)
        self._provider_summary_rows: Optional[List[Dict[str, Any]]] = None
        self._national_cmgs: Optional[List[CaseMixGroupSnapshot]] = None

    # ------------------------------------------------------------------
    # Metadata helpers
    # ------------------------------------------------------------------

    def _load_metadata(self) -> List[Dict[str, Any]]:
        if self._metadata is not None:
            return self._metadata
        resp = self._client.get(settings.cms_metadata_url)
        resp.raise_for_status()
        data = resp.json()
        self._metadata = data.get('dataset', [])
        return self._metadata

    def _find_dataset_record(self, title_contains: str) -> Dict[str, Any]:
        catalog = self._load_metadata()
        matches = [e for e in catalog if title_contains.lower() in e.get('title', '').lower()]
        if not matches:
            raise ValueError(f'CMS metadata: no dataset matching "{title_contains}"')
        return matches[0]

    def _get_api_url(self, record: Dict[str, Any]) -> str:
        for dist in record.get('distribution', []):
            if dist.get('format', '').upper() == 'API' and dist.get('accessURL'):
                return dist['accessURL']
        raise ValueError('No API accessURL in dataset record')

    # ------------------------------------------------------------------
    # Field-name detection (dataset schema can change between CY releases)
    # ------------------------------------------------------------------

    def _choose_field(self, row: Dict[str, Any], include: Sequence[str], exclude: Sequence[str] = ()) -> str | None:
        upper = {k.upper(): k for k in row}
        candidates = [k for k in upper if all(t in k for t in include) and not any(x in k for x in exclude)]
        return upper[candidates[0]] if candidates else None

    def _choose_field_strict(self, row: Dict[str, Any], include: Sequence[str], exclude: Sequence[str] = ()) -> str:
        f = self._choose_field(row, include, exclude)
        if f is None:
            raise KeyError(f'No field matching {include} in row keys')
        return f

    def _choose_field_from_patterns(self, row: Dict[str, Any], patterns: Sequence[Sequence[str]], exclude: Sequence[str] = ()) -> str:
        for p in patterns:
            try:
                return self._choose_field_strict(row, p, exclude)
            except KeyError:
                continue
        raise KeyError(f'No field matching any of {patterns}')

    def _provider_summary_fields(self, sample: Dict[str, Any]) -> Dict[str, str]:
        return {
            'provider_id':       self._choose_field_strict(sample, ['PRVDR', 'ID']),
            'provider_name':     self._choose_field_strict(sample, ['PRVDR', 'NAME']),
            'state':             self._choose_field_strict(sample, ['STATE']),
            'summary_category':  self._choose_field_strict(sample, ['SMRY', 'CTGRY']),
            'total_episodes':    self._choose_field_strict(sample, ['TOT', 'EPSD']),
            'lupa_episodes':     self._choose_field_strict(sample, ['LUPA', 'EPSDS']),
            'total_payment':     self._choose_field_strict(sample, ['TOT', 'MDCR', 'PYMT']),
        }

    def _group_fields(self, sample: Dict[str, Any]) -> Dict[str, str | None]:
        return {
            'group_code':    self._choose_field_from_patterns(sample, [['GRPNG'], ['SRVC', 'CTGRY'], ['SMRY', 'CTGRY']]),
            'group_desc':    self._choose_field_from_patterns(sample, [['GRPNG', 'DESC'], ['SRVC', 'CTGRY'], ['SMRY', 'CTGRY']]),
            'episode_count': self._choose_field_from_patterns(sample, [['TOT', 'EPSD'], ['TOT', 'STAY']], exclude=['LUPA']),
            'avg_payment':   self._choose_field_from_patterns(sample, [['AVG', 'PYMT'], ['TOT', 'MDCR', 'PYMT']]),
            'state':         self._choose_field(sample, ['STATE']),
            'provider_id':   self._choose_field(sample, ['PRVDR', 'ID']),
        }

    # ------------------------------------------------------------------
    # Full-dataset fetch + cache (API ignores all filter params)
    # ------------------------------------------------------------------

    def _full_dataset_cache_path(self, label: str) -> Path:
        return self.snapshot_path.parent / f'cms_{label}_full.json'

    def _fetch_full_dataset(self, api_url: str, cache_label: str) -> List[Dict[str, Any]]:
        cache = self._full_dataset_cache_path(cache_label)
        if cache.exists():
            with cache.open('r', encoding='utf-8') as f:
                return json.load(f)
        resp = self._client.get(api_url)
        resp.raise_for_status()
        rows = resp.json()
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open('w', encoding='utf-8') as f:
            json.dump(rows, f)
        return rows

    def _get_provider_summary_rows(self) -> List[Dict[str, Any]]:
        if self._provider_summary_rows is None:
            record = self._find_dataset_record(settings.provider_summary_title)
            api_url = self._get_api_url(record)
            self._provider_summary_rows = self._fetch_full_dataset(api_url, 'provider_summary')
        return self._provider_summary_rows

    # ------------------------------------------------------------------
    # National case-mix groups (used as proxy for all agencies — the API
    # cannot filter the service dataset by provider either)
    # ------------------------------------------------------------------

    def _get_national_cmgs(self) -> List[CaseMixGroupSnapshot]:
        if self._national_cmgs is not None:
            return self._national_cmgs
        cache = self.snapshot_path.parent / 'cms_national_cmg.json'
        if cache.exists():
            with cache.open('r', encoding='utf-8') as f:
                self._national_cmgs = [CaseMixGroupSnapshot(**g) for g in json.load(f)]
            return self._national_cmgs

        grp_record = self._find_dataset_record(settings.provider_service_title)
        grp_api = self._get_api_url(grp_record)
        rows = self._fetch_full_dataset(grp_api, 'provider_service')
        if not rows:
            self._national_cmgs = []
            return self._national_cmgs

        gf = self._group_fields(rows[0])
        seen: set[str] = set()
        groups: List[CaseMixGroupSnapshot] = []
        for row in rows:
            code = str(row.get(gf['group_code'], '') or '').strip()
            if not code or code in seen or code in ('NATIONAL TOTAL', 'STATE TOTAL'):
                continue
            seen.add(code)
            groups.append(CaseMixGroupSnapshot(
                code=code,
                description=str(row.get(gf['group_desc'], '') or ''),
                avg_full_payment=self._safe_float(row.get(gf['avg_payment'])),
                episode_count=self._safe_int(row.get(gf['episode_count'])),
            ))

        groups.sort(key=lambda g: g.episode_count, reverse=True)
        cache.parent.mkdir(parents=True, exist_ok=True)
        with cache.open('w', encoding='utf-8') as f:
            json.dump([g.__dict__ for g in groups], f)
        self._national_cmgs = groups
        return groups

    # ------------------------------------------------------------------
    # Per-snapshot cache (one file per agency)
    # ------------------------------------------------------------------

    def _cache_path(self, selector: str) -> Path:
        safe = re.sub(r'[^a-zA-Z0-9]', '_', selector).strip('_')
        return self.snapshot_path.parent / f'cms_{safe}.json'

    def _load_cached_snapshot(self, selector: str) -> Optional[Dict[str, Any]]:
        path = self._cache_path(selector)
        if path.exists():
            with path.open('r', encoding='utf-8') as f:
                data = json.load(f)
            if data.get('provider_selector') and isinstance(data.get('case_mix_groups'), list):
                return data
        # Fall back to legacy single-file cache
        if self.snapshot_path.exists():
            with self.snapshot_path.open('r', encoding='utf-8') as f:
                data = json.load(f)
            if data.get('provider_selector') == selector and isinstance(data.get('case_mix_groups'), list):
                return data
        return None

    def _save_snapshot(self, selector: str, payload: Dict[str, Any]) -> None:
        path = self._cache_path(selector)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('w', encoding='utf-8') as f:
            json.dump(payload, f, indent=2)

    # ------------------------------------------------------------------
    # Safe type coercions
    # ------------------------------------------------------------------

    def _safe_int(self, value: Any) -> int:
        try:
            return int(float(value)) if value not in (None, '') else 0
        except (ValueError, TypeError):
            return 0

    def _safe_float(self, value: Any) -> float:
        try:
            return float(value) if value not in (None, '') else 0.0
        except (ValueError, TypeError):
            return 0.0

    # ------------------------------------------------------------------
    # Snapshot builder from a provider summary row
    # ------------------------------------------------------------------

    def _snapshot_from_row(
        self,
        row: Dict[str, Any],
        fields: Dict[str, str],
        selector: str,
        cmgs: List[CaseMixGroupSnapshot],
    ) -> AgencySnapshot:
        total_episodes = self._safe_int(row.get(fields['total_episodes']))
        lupa_episodes  = self._safe_int(row.get(fields['lupa_episodes']))
        total_payment  = self._safe_float(row.get(fields['total_payment']))
        avg_payment    = total_payment / total_episodes if total_episodes else 0.0
        return AgencySnapshot(
            provider_selector=selector,
            total_episodes=total_episodes,
            lupa_episodes=lupa_episodes,
            lupa_rate=lupa_episodes / max(1, total_episodes),
            avg_payment=avg_payment,
            case_mix_groups=cmgs,
            snapshot_time=str(row.get('YEAR', '') or ''),
            provider_name=str(row.get(fields['provider_name'], '') or '').title(),
            ccn=str(row.get(fields['provider_id'], '') or ''),
            state=str(row.get(fields['state'], '') or ''),
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def fetch_snapshot(self, provider_selector: str) -> AgencySnapshot:
        cached = self._load_cached_snapshot(provider_selector)
        if cached:
            cached['case_mix_groups'] = [CaseMixGroupSnapshot(**g) for g in cached['case_mix_groups']]
            return AgencySnapshot(**{k: v for k, v in cached.items() if k in AgencySnapshot.__dataclass_fields__})

        all_rows = self._get_provider_summary_rows()
        fields   = self._provider_summary_fields(all_rows[0])
        sel      = self._parse_selector(provider_selector)

        if sel['kind'] == 'CCN':
            matches = [r for r in all_rows
                       if r.get(fields['provider_id']) == sel['value']
                       and r.get(fields['summary_category']) == _CATEGORY_PROVIDER]
        elif sel['kind'] == 'NAME':
            matches = [r for r in all_rows if r.get(fields['provider_name']) == sel['value']]
        elif sel['kind'] == 'STATE':
            val = sel['value'].upper()
            if val == 'NATIONAL TOTAL':
                matches = [r for r in all_rows if r.get(fields['summary_category']) == _CATEGORY_NATION]
            else:
                matches = [r for r in all_rows
                           if r.get(fields['summary_category']) == _CATEGORY_STATE
                           and str(r.get(fields['state'], '') or '').upper() == val]
        else:
            raise ValueError(f'Unsupported selector kind: {sel["kind"]}')

        if not matches:
            raise ValueError(f'No CMS data found for selector: {provider_selector}')

        cmgs     = self._get_national_cmgs()
        snapshot = self._snapshot_from_row(matches[0], fields, provider_selector, cmgs)
        serialized = snapshot.__dict__.copy()
        serialized['case_mix_groups'] = [g.__dict__ for g in snapshot.case_mix_groups]
        self._save_snapshot(provider_selector, serialized)
        return snapshot

    def fetch_top_agencies(self, n: int = 5) -> List[AgencySnapshot]:
        all_rows = self._get_provider_summary_rows()
        fields   = self._provider_summary_fields(all_rows[0])

        providers = [
            r for r in all_rows
            if r.get(fields['summary_category']) == _CATEGORY_PROVIDER
            and str(r.get(fields['provider_id'], '') or '').strip().isdigit()
        ]
        providers.sort(key=lambda r: self._safe_int(r.get(fields['total_episodes'])), reverse=True)

        cmgs = self._get_national_cmgs()
        snapshots: List[AgencySnapshot] = []
        for row in providers[:n]:
            ccn      = str(row.get(fields['provider_id'], '') or '').strip()
            selector = f'CCN:{ccn}'
            cached   = self._load_cached_snapshot(selector)
            if cached:
                cached['case_mix_groups'] = [CaseMixGroupSnapshot(**g) for g in cached['case_mix_groups']]
                snapshots.append(AgencySnapshot(**{k: v for k, v in cached.items() if k in AgencySnapshot.__dataclass_fields__}))
                continue
            snap = self._snapshot_from_row(row, fields, selector, cmgs)
            serialized = snap.__dict__.copy()
            serialized['case_mix_groups'] = [g.__dict__ for g in snap.case_mix_groups]
            self._save_snapshot(selector, serialized)
            snapshots.append(snap)

        return snapshots

    def _parse_selector(self, selector: str) -> Dict[str, str]:
        if ':' in selector:
            kind, value = selector.split(':', 1)
            return {'kind': kind.strip().upper(), 'value': value.strip()}
        return {'kind': 'NAME', 'value': selector.strip()}
