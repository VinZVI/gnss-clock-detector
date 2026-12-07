"""
Чистый слой базы данных SQLAlchemy 2.0 (Слой 2, без Flask).

5 таблиц:
  - satellite_meta           — паспорта КА ГЛОНАСС (.glo)
  - satellite_status_history — официальная история статусов здоровья (.hlt), вечная
  - sat_clock                — сырые 5-минутные смещения часов (скользящее окно)
  - satellite_daily_features — суточные метрологические признаки СЧВ (ADEV/HDEV), вечные
  - etl_log                  — журнал загруженных файлов для дедупликации
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    Engine,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from . import config


def utcnow() -> datetime:
    """Naive UTC datetime для единообразного хранения в PostgreSQL и SQLite."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Базовый класс декларативных ORM-моделей."""


class SatelliteMeta(Base):
    """Паспортные данные спутника ГЛОНАСС (из .glo файлов)."""

    __tablename__ = "satellite_meta"

    sat_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    sat_num: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    sat_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    system: Mapped[str] = mapped_column(String(20), default="GLONASS")
    plane: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    slot: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    launch_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    in_service_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    commission_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    assessment_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    def as_dict(self) -> dict:
        return {
            "sat_id": self.sat_id,
            "sat_num": self.sat_num,
            "sat_type": self.sat_type,
            "system": self.system,
            "plane": self.plane,
            "slot": self.slot,
            "launch_date": self.launch_date.isoformat() if self.launch_date else None,
            "in_service_date": self.in_service_date.isoformat() if self.in_service_date else None,
            "commission_date": self.commission_date.isoformat() if self.commission_date else None,
            "assessment_date": self.assessment_date.isoformat() if self.assessment_date else None,
        }


class SatelliteStatusHistory(Base):
    """Официальная история состояний (здоровье/ТО) из .hlt файлов. Хранится бессрочно."""

    __tablename__ = "satellite_status_history"
    __table_args__ = (
        UniqueConstraint("sat_id", "start_epoch", "end_epoch", name="uix_sat_status_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sat_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("satellite_meta.sat_id"), nullable=False, index=True
    )
    start_epoch: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_epoch: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    def as_dict(self) -> dict:
        return {
            "sat_id": self.sat_id,
            "start_epoch": self.start_epoch.isoformat(),
            "end_epoch": self.end_epoch.isoformat(),
            "status_code": self.status_code,
        }


class SatClock(Base):
    """Сырые 5-минутные смещения часов ГЛОНАСС (clock_bias в наносекундах)."""

    __tablename__ = "sat_clock"
    __table_args__ = (
        UniqueConstraint("sat_id", "epoch", "product_type", name="uix_sat_epoch_product"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sat_id: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    epoch: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    clock_bias: Mapped[float] = mapped_column(Float, nullable=False)
    product_type: Mapped[str] = mapped_column(String(10), default="ultra", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class SatelliteDailyFeature(Base):
    """Суточные метрологические признаки СЧВ (ADEV, HDEV, дрейф, скачки). Хранится бессрочно."""

    __tablename__ = "satellite_daily_features"
    __table_args__ = (UniqueConstraint("sat_id", "date", name="uix_sat_daily_feature"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sat_id: Mapped[str] = mapped_column(
        String(10), ForeignKey("satellite_meta.sat_id"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(String(10), default="rapid")

    samples_count: Mapped[int] = mapped_column(Integer, default=0)
    health_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Overlapping Allan Deviation (безразм., фаза в секундах)
    adev_300: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    adev_900: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    adev_1800: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    adev_3600: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Overlapping Hadamard Deviation (инвариантен к линейному дрейфу частоты)
    hdev_300: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hdev_900: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hdev_1800: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hdev_3600: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Параметры дрейфа и шума
    drift_linear: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # a1, нс/с
    drift_quad: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # a2, нс/с²
    noise_rms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # нс
    max_jump: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # нс

    # Выбросы и официальный статус здоровья за сутки
    mad_anomalies: Mapped[int] = mapped_column(Integer, default=0)
    hidden_anomalies: Mapped[int] = mapped_column(Integer, default=0)
    hlt_unhealthy_minutes: Mapped[int] = mapped_column(Integer, default=0)

    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    def as_dict(self) -> dict:
        return {
            "sat_id": self.sat_id,
            "date": self.date.isoformat(),
            "product_type": self.product_type,
            "samples_count": self.samples_count,
            "health_index": self.health_index,
            "adev_300": self.adev_300,
            "adev_900": self.adev_900,
            "adev_1800": self.adev_1800,
            "adev_3600": self.adev_3600,
            "hdev_300": self.hdev_300,
            "hdev_900": self.hdev_900,
            "hdev_1800": self.hdev_1800,
            "hdev_3600": self.hdev_3600,
            "drift_linear": self.drift_linear,
            "drift_quad": self.drift_quad,
            "noise_rms": self.noise_rms,
            "max_jump": self.max_jump,
            "mad_anomalies": self.mad_anomalies,
            "hidden_anomalies": self.hidden_anomalies,
            "hlt_unhealthy_minutes": self.hlt_unhealthy_minutes,
        }


class EtlLog(Base):
    """Журнал загруженных FTP-файлов для идемпотентной дедупликации."""

    __tablename__ = "etl_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    ftp_file: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    processed_sats: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    records_raw: Mapped[int] = mapped_column(Integer, default=0)
    records_new: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="running")
    message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


def create_db_engine(uri: Optional[str] = None) -> Engine:
    """Создаёт SQLAlchemy Engine для PostgreSQL (Supabase) или SQLite."""
    target_uri = uri or config.DATABASE_URI
    kwargs: dict = {}
    if not target_uri.startswith("sqlite"):
        kwargs.update(config.SQLALCHEMY_ENGINE_OPTIONS)
    return create_engine(target_uri, **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Создаёт фабрику сессий для заданного движка."""
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Создаёт отсутствующие таблицы по ORM-схеме."""
    Base.metadata.create_all(engine)
