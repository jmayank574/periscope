from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    db_url: str = Field('sqlite:///periscope.db')
    agency_selector: str = Field('STATE:NATIONAL TOTAL')
    cms_snapshot_path: Path = Path('data/cms_snapshot.json')
    cms_metadata_url: str = 'https://data.cms.gov/data.json'
    provider_summary_title: str = 'Medicare Post-Acute Care Utilization - Home Health Agency by Geography and Provider'
    provider_service_title: str = 'Medicare Post-Acute Care Utilization - Home Health Agency by Geography, Provider and Service'
    default_open_period_fraction: float = 0.08
    # Hard cap so national/state selectors don't generate millions of periods
    max_simulated_periods: int = 150
    random_seed: int = 2026
    national_30day_base_rate: float = 2100.0
    avg_per_visit_rate: float = 165.0
    noa_grace_period_days: int = 5
    default_lupa_threshold: int = 4
    default_clipped_full_payment: float = 2100.0
    # TODO: refine from CY2026 PDGM per-visit rates (avg visits per LUPA period * per-visit rate)
    est_lupa_payment: float = 500.0
    # Loaded from .env; never logged or returned in responses
    anthropic_api_key: str = Field('')
    # Allow the React frontend origin. Set FRONTEND_ORIGIN on Railway for the Vercel URL.
    frontend_origin: str = Field('http://localhost:5173')

    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        extra='ignore',
    )



    @property
    def noa_grace_period(self):
        from datetime import timedelta
        return timedelta(days=self.noa_grace_period_days)


settings = Settings()
