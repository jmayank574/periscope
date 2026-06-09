from __future__ import annotations
import json
from dataclasses import dataclass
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


class CMSClient:
    def __init__(self, snapshot_path: Path = settings.cms_snapshot_path):
        self.snapshot_path = snapshot_path
        self._metadata: Optional[List[Dict[str, Any]]] = None
        self._client = httpx.Client(timeout=30.0)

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
        matches = [entry for entry in catalog if title_contains.lower() in entry.get('title', '').lower()]
        if not matches:
            raise ValueError(f'CMS metadata did not contain a dataset matching title: {title_contains}')
        return matches[0]

    def _get_api_url(self, record: Dict[str, Any]) -> str:
        for distribution in record.get('distribution', []):
            if distribution.get('format', '').upper() == 'API' and distribution.get('accessURL'):
                return distribution['accessURL']
        raise ValueError('Unable to locate API accessURL for dataset record')

    def _get_sample_row(self, api_url: str) -> Dict[str, Any]:
        resp = self._client.get(api_url, params={'$limit': 1})
        resp.raise_for_status()
        rows = resp.json()
        if not rows:
            raise ValueError(f'No sample row returned from {api_url}')
        return rows[0]

    def _choose_field(self, row: Dict[str, Any], include: Sequence[str], exclude: Sequence[str] = ()) -> str | None:
        upper = {key.upper(): key for key in row}
        candidates = [key for key in upper if all(token in key for token in include) and not any(ex in key for ex in exclude)]
        if not candidates:
            return None
        return upper[candidates[0]]

    def _choose_field_strict(self, row: Dict[str, Any], include: Sequence[str], exclude: Sequence[str] = ()) -> str:
        field = self._choose_field(row, include, exclude)
        if field is None:
            raise KeyError(f'Could not find field matching {include} in row keys')
        return field

    def _choose_field_from_patterns(self, row: Dict[str, Any], patterns: Sequence[Sequence[str]], exclude: Sequence[str] = ()) -> str:
        for pattern in patterns:
            try:
                return self._choose_field_strict(row, pattern, exclude)
            except KeyError:
                continue
        raise KeyError(f'Could not find any field matching patterns {patterns} in row keys')

    def _field_candidates_provider_summary(self, row: Dict[str, Any]) -> Dict[str, str]:
        result = {
            'provider_id': self._choose_field_strict(row, ['PRVDR', 'ID']),
            'provider_name': self._choose_field_strict(row, ['PRVDR', 'NAME']),
            'state': self._choose_field_strict(row, ['STATE']),
            'summary_category': self._choose_field_strict(row, ['SMRY', 'CTGRY']),
            'total_episodes': self._choose_field_strict(row, ['TOT', 'EPSD']),
            'lupa_episodes': self._choose_field_strict(row, ['LUPA', 'EPSDS']),
            'provider_total_payment': self._choose_field_strict(row, ['TOT', 'MDCR', 'PYMT']),
        }
        return result

    def _field_candidates_group(self, row: Dict[str, Any]) -> Dict[str, str | None]:
        return {
            'group_code': self._choose_field_from_patterns(row, [['GRPNG'], ['SRVC', 'CTGRY'], ['SMRY', 'CTGRY'], ['GRPNG', 'CODE']]),
            'group_description': self._choose_field_from_patterns(row, [['GRPNG', 'DESC'], ['SRVC', 'CTGRY'], ['SMRY', 'CTGRY']]),
            'group_episode_count': self._choose_field_from_patterns(row, [['TOT', 'EPSD'], ['TOT', 'EPSDS'], ['TOT', 'EPSD'], ['TOT', 'STAY']], exclude=['LUPA']),
            'group_avg_payment': self._choose_field_from_patterns(row, [['AVG', 'PYMT'], ['TOT', 'MDCR', 'PYMT'], ['TOT', 'MDCR', 'STDZD', 'PYMT']]),
            'state': self._choose_field(row, ['STATE']),
            'provider_id': self._choose_field(row, ['PRVDR', 'ID']),
            'provider_name': self._choose_field(row, ['PRVDR', 'NAME']),
        }

    def _parse_selector(self, selector: str) -> Dict[str, str]:
        if ':' in selector:
            kind, value = selector.split(':', 1)
            return {'kind': kind.strip().upper(), 'value': value.strip()}
        return {'kind': 'NAME', 'value': selector.strip()}

    def _query_rows(self, api_url: str, filters: Dict[str, str], limit: int = 5000) -> List[Dict[str, Any]]:
        params = {'$limit': limit}
        params.update(filters)
        resp = self._client.get(api_url, params=params)
        resp.raise_for_status()
        return resp.json()

    def _safe_int(self, value: Any) -> int:
        if value is None or value == '':
            return 0
        return int(float(value))

    def _safe_float(self, value: Any) -> float:
        if value is None or value == '':
            return 0.0
        return float(value)

    def _load_cached_snapshot(self) -> Optional[Dict[str, Any]]:
        if not self.snapshot_path.exists():
            return None
        with self.snapshot_path.open('r', encoding='utf-8') as handle:
            data = json.load(handle)
        if data.get('provider_selector') and isinstance(data.get('case_mix_groups'), list):
            return data
        return None

    def _save_snapshot(self, payload: Dict[str, Any]) -> None:
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        with self.snapshot_path.open('w', encoding='utf-8') as handle:
            json.dump(payload, handle, indent=2)

    def fetch_snapshot(self, provider_selector: str) -> AgencySnapshot:
        cached = self._load_cached_snapshot()
        if cached and cached.get('provider_selector') == provider_selector:
            cached['case_mix_groups'] = [CaseMixGroupSnapshot(**group) for group in cached.get('case_mix_groups', [])]
            return AgencySnapshot(**cached)

        provider_summary_record = self._find_dataset_record(settings.provider_summary_title)
        provider_summary_api = self._get_api_url(provider_summary_record)
        provider_sample = self._get_sample_row(provider_summary_api)
        fields = self._field_candidates_provider_summary(provider_sample)

        selector = self._parse_selector(provider_selector)
        filters: Dict[str, str] = {'SMRY_CTGRY': 'PRVDR'}
        if selector['kind'] == 'CCN':
            filters[fields['provider_id']] = selector['value']
        elif selector['kind'] == 'NAME':
            filters[fields['provider_name']] = selector['value']
        elif selector['kind'] == 'STATE':
            filters[fields['state']] = selector['value']
            filters['SMRY_CTGRY'] = 'STATE'
        else:
            raise ValueError(f'Unsupported selector type: {selector["kind"]}')

        rows = self._query_rows(provider_summary_api, filters, limit=1)
        if not rows:
            if selector['kind'] == 'STATE':
                raise ValueError(f'No state-level data found for {selector["value"]}')
            raise ValueError(f'No provider summary found for selector {provider_selector}')
        provider_row = rows[0]

        grp_record = self._find_dataset_record(settings.provider_service_title)
        grp_api = self._get_api_url(grp_record)
        group_sample = self._get_sample_row(grp_api)
        group_fields = self._field_candidates_group(group_sample)

        group_filters: Dict[str, str] = {}
        if selector['kind'] == 'CCN':
            if not group_fields['provider_id']:
                raise KeyError('Could not find provider ID field in group dataset')
            group_filters[group_fields['provider_id']] = selector['value']
        elif selector['kind'] == 'NAME':
            if not group_fields['provider_name']:
                raise KeyError('Could not find provider name field in group dataset')
            group_filters[group_fields['provider_name']] = selector['value']
        elif selector['kind'] == 'STATE':
            if group_fields['state']:
                group_filters[group_fields['state']] = selector['value']
            elif 'STATE' in group_sample:
                group_filters['STATE'] = selector['value']
        group_rows = self._query_rows(grp_api, group_filters, limit=1000)
        case_mix_groups = []
        for row in group_rows:
            try:
                code = row.get(group_fields['group_code'], '')
                if not code:
                    continue
                description = row.get(group_fields['group_description'], '')
                avg_payment = self._safe_float(row.get(group_fields['group_avg_payment']))
                episode_count = self._safe_int(row.get(group_fields['group_episode_count']))
                case_mix_groups.append(CaseMixGroupSnapshot(
                    code=code,
                    description=description,
                    avg_full_payment=avg_payment,
                    episode_count=episode_count,
                ))
            except KeyError:
                continue

        case_mix_groups.sort(key=lambda item: item.episode_count, reverse=True)
        avg_payment = self._safe_float(provider_row.get(fields.get('avg_payment', ''), None))
        if avg_payment <= 0.0:
            total_payment = self._safe_float(provider_row.get(fields['provider_total_payment']))
            total_episodes = self._safe_int(provider_row.get(fields['total_episodes']))
            avg_payment = total_payment / total_episodes if total_episodes else 0.0

        snapshot = AgencySnapshot(
            provider_selector=provider_selector,
            total_episodes=self._safe_int(provider_row.get(fields['total_episodes'])),
            lupa_episodes=self._safe_int(provider_row.get(fields['lupa_episodes'])),
            lupa_rate=(self._safe_int(provider_row.get(fields['lupa_episodes'])) / max(1, self._safe_int(provider_row.get(fields['total_episodes'])))),
            avg_payment=avg_payment,
            case_mix_groups=case_mix_groups,
            snapshot_time=provider_row.get('YEAR', '') or '',
        )
        serialized = snapshot.__dict__.copy()
        serialized['case_mix_groups'] = [group.__dict__ for group in snapshot.case_mix_groups]
        self._save_snapshot(serialized)
        return snapshot
