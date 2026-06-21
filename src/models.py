from enum import Enum
from datetime import datetime
from sqlalchemy import Boolean, Column, Date, DateTime, Enum as SQLAEnum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class PayerType(Enum):
    MEDICARE_FFS = 'Medicare FFS'
    MEDICARE_ADVANTAGE = 'Medicare Advantage'


class PeriodStatus(Enum):
    OPEN = 'open'
    CLOSED = 'closed'


class Base(DeclarativeBase):
    pass


class Agency(Base):
    __tablename__ = 'agency'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    selector: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    ccn: Mapped[str | None] = mapped_column(String(10), nullable=True)
    state: Mapped[str | None] = mapped_column(String(4), nullable=True)
    total_episodes: Mapped[int] = mapped_column(Integer, nullable=False)
    lupa_episodes: Mapped[int] = mapped_column(Integer, nullable=False)
    lupa_rate: Mapped[float] = mapped_column(Numeric(7, 4), nullable=False)
    avg_payment: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    # TOT_MDCR_PYMT from the CMS provider-level summary row (reconstructed as avg_payment *
    # total_episodes). Exact; unaffected by the group-row 1,000-cap.
    total_dollar_exposure: Mapped[float] = mapped_column(
        Numeric(18, 2), nullable=False, server_default='0'
    )

    case_mix_groups = relationship('CaseMixGroup', back_populates='agency', cascade='all, delete-orphan')
    periods = relationship('Period', back_populates='agency', cascade='all, delete-orphan')


class CaseMixGroup(Base):
    __tablename__ = 'case_mix_group'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey('agency.id'), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    weight: Mapped[float] = mapped_column(Numeric(7, 4), nullable=False)
    lupa_threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    avg_per_visit_rate: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    avg_full_payment: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)

    agency = relationship('Agency', back_populates='case_mix_groups')
    periods = relationship('Period', back_populates='case_mix_group')


class Period(Base):
    __tablename__ = 'period'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[str] = mapped_column(String(128), nullable=False)
    patient_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    primary_dx: Mapped[str | None] = mapped_column(String(256), nullable=True)
    agency_id: Mapped[int] = mapped_column(ForeignKey('agency.id'), nullable=False)
    case_mix_group_id: Mapped[int] = mapped_column(ForeignKey('case_mix_group.id'), nullable=False)
    start_of_care: Mapped[Date] = mapped_column(Date, nullable=False)
    period_start: Mapped[Date] = mapped_column(Date, nullable=False)
    period_end: Mapped[Date] = mapped_column(Date, nullable=False)
    visits_completed: Mapped[int] = mapped_column(Integer, nullable=False)
    visits_scheduled_remaining: Mapped[int] = mapped_column(Integer, nullable=False)
    payer_type: Mapped[PayerType] = mapped_column(SQLAEnum(PayerType), nullable=False)
    noa_filed_date: Mapped[Date | None] = mapped_column(Date, nullable=True)
    face_to_face_documented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    plan_of_care_signed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    authorization_on_file: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status: Mapped[PeriodStatus] = mapped_column(SQLAEnum(PeriodStatus), nullable=False)

    agency = relationship('Agency', back_populates='periods')
    case_mix_group = relationship('CaseMixGroup', back_populates='periods')
    risk_flags = relationship('RiskFlag', back_populates='period', cascade='all, delete-orphan')


class RiskFlag(Base):
    __tablename__ = 'risk_flag'

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey('period.id'), nullable=False)
    type: Mapped[str] = mapped_column(String(64), nullable=False)
    dollars_at_risk: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    days_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    draft_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default='open')
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    period = relationship('Period', back_populates='risk_flags')
