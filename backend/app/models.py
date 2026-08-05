from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Hub(Base):
    __tablename__ = "hubs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    city: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(20))
    center_lng: Mapped[float] = mapped_column(Float)
    center_lat: Mapped[float] = mapped_column(Float)
    sort_order: Mapped[int] = mapped_column(Integer)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    area: Mapped[AreaProfile | None] = relationship(
        back_populates="hub", cascade="all, delete-orphan", uselist=False
    )
    provider_calibrations: Mapped[list[ProviderCalibration]] = relationship(
        back_populates="hub", cascade="all, delete-orphan"
    )


class AreaProfile(Base):
    __tablename__ = "area_profiles"
    __table_args__ = (UniqueConstraint("hub_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    hub_id: Mapped[int] = mapped_column(ForeignKey("hubs.id", ondelete="CASCADE"))
    west: Mapped[float] = mapped_column(Float)
    south: Mapped[float] = mapped_column(Float)
    east: Mapped[float] = mapped_column(Float)
    north: Mapped[float] = mapped_column(Float)
    center_lng: Mapped[float] = mapped_column(Float)
    center_lat: Mapped[float] = mapped_column(Float)
    zoom: Mapped[int] = mapped_column(Integer)
    actual_west: Mapped[float] = mapped_column(Float)
    actual_south: Mapped[float] = mapped_column(Float)
    actual_east: Mapped[float] = mapped_column(Float)
    actual_north: Mapped[float] = mapped_column(Float)
    aspect_ratio: Mapped[str] = mapped_column(String(5), default="1:1")
    image_width: Mapped[int] = mapped_column(Integer, default=1024)
    image_height: Mapped[int] = mapped_column(Integer, default=1024)
    calibration_status: Mapped[str] = mapped_column(String(20), default="pending")
    calibrated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calibration_base_key: Mapped[str | None] = mapped_column(String(300))
    calibration_traffic_key: Mapped[str | None] = mapped_column(String(300))
    changed_pixel_ratio: Mapped[float | None] = mapped_column(Float)
    version: Mapped[int] = mapped_column(Integer, default=1)

    hub: Mapped[Hub] = relationship(back_populates="area")


class ProviderCalibration(Base):
    __tablename__ = "provider_calibrations"
    __table_args__ = (UniqueConstraint("hub_id", "provider"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    hub_id: Mapped[int] = mapped_column(ForeignKey("hubs.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(20))
    area_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    calibrated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    base_key: Mapped[str | None] = mapped_column(String(300))
    traffic_key: Mapped[str | None] = mapped_column(String(300))
    changed_pixel_ratio: Mapped[float | None] = mapped_column(Float)
    center_lng: Mapped[float | None] = mapped_column(Float)
    center_lat: Mapped[float | None] = mapped_column(Float)
    zoom: Mapped[int | None] = mapped_column(Integer)
    actual_west: Mapped[float | None] = mapped_column(Float)
    actual_south: Mapped[float | None] = mapped_column(Float)
    actual_east: Mapped[float | None] = mapped_column(Float)
    actual_north: Mapped[float | None] = mapped_column(Float)

    hub: Mapped[Hub] = relationship(back_populates="provider_calibrations")


class CaptureTask(Base):
    __tablename__ = "capture_tasks"
    __table_args__ = (
        Index(
            "uq_capture_tasks_active_date",
            "capture_date",
            "provider",
            unique=True,
            sqlite_where=text(
                "status IN ('awaiting_confirmation', 'scheduled', 'running')"
            ),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), default="amap")
    capture_date: Mapped[date] = mapped_column(Date)
    timezone: Mapped[str] = mapped_column(String(60))
    interval_minutes: Mapped[int] = mapped_column(Integer, default=15)
    start_time: Mapped[str] = mapped_column(String(5), default="00:00")
    end_time: Mapped[str] = mapped_column(String(5), default="23:45")
    status: Mapped[str] = mapped_column(String(30), default="scheduled")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expected_count: Mapped[int] = mapped_column(Integer)

    snapshots: Mapped[list[TaskHubSnapshot]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    items: Mapped[list[CaptureItem]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class TaskHubSnapshot(Base):
    __tablename__ = "task_hub_snapshots"
    __table_args__ = (UniqueConstraint("task_id", "hub_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("capture_tasks.id", ondelete="CASCADE"))
    hub_id: Mapped[int] = mapped_column(ForeignKey("hubs.id"))
    hub_name: Mapped[str] = mapped_column(String(80))
    area_version: Mapped[int] = mapped_column(Integer)
    west: Mapped[float] = mapped_column(Float)
    south: Mapped[float] = mapped_column(Float)
    east: Mapped[float] = mapped_column(Float)
    north: Mapped[float] = mapped_column(Float)
    center_lng: Mapped[float] = mapped_column(Float)
    center_lat: Mapped[float] = mapped_column(Float)
    zoom: Mapped[int] = mapped_column(Integer)
    actual_west: Mapped[float] = mapped_column(Float)
    actual_south: Mapped[float] = mapped_column(Float)
    actual_east: Mapped[float] = mapped_column(Float)
    actual_north: Mapped[float] = mapped_column(Float)
    aspect_ratio: Mapped[str] = mapped_column(String(5), default="1:1")
    image_width: Mapped[int] = mapped_column(Integer, default=1024)
    image_height: Mapped[int] = mapped_column(Integer, default=1024)
    calibration_base_key: Mapped[str] = mapped_column(String(300))
    calibration_traffic_key: Mapped[str] = mapped_column(String(300))
    calibration_changed_pixel_ratio: Mapped[float] = mapped_column(Float)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped[CaptureTask] = relationship(back_populates="snapshots")


class CaptureItem(Base):
    __tablename__ = "capture_items"
    __table_args__ = (UniqueConstraint("task_id", "hub_id", "scheduled_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("capture_tasks.id", ondelete="CASCADE"))
    hub_id: Mapped[int] = mapped_column(ForeignKey("hubs.id"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    storage_key: Mapped[str | None] = mapped_column(String(500))
    content_type: Mapped[str | None] = mapped_column(String(80))
    http_status: Mapped[int | None] = mapped_column(Integer)
    provider_code: Mapped[str | None] = mapped_column(String(80))
    validation_status: Mapped[str | None] = mapped_column(String(30))
    file_size: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64))
    error_summary: Mapped[str | None] = mapped_column(String(500))

    task: Mapped[CaptureTask] = relationship(back_populates="items")


class ExportArtifact(Base):
    __tablename__ = "export_artifacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("capture_tasks.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30), default="pending")
    storage_key: Mapped[str | None] = mapped_column(String(500))
    file_size: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    actor: Mapped[str] = mapped_column(String(80), default="admin")
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    detail: Mapped[str | None] = mapped_column(String(500))
