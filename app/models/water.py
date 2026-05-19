import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class UserRole(str, enum.Enum):
    admin = "admin"
    operator = "operator"
    viewer = "viewer"


class SensorStatus(str, enum.Enum):
    active = "active"
    inactive = "inactive"
    maintenance = "maintenance"
    offline = "offline"


class AlertSeverity(str, enum.Enum):
    info = "info"
    warning = "warning"
    critical = "critical"


class AlertStatus(str, enum.Enum):
    active = "active"
    acknowledged = "acknowledged"
    resolved = "resolved"


class ReportStatus(str, enum.Enum):
    generated = "generated"
    failed = "failed"


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), default=UserRole.operator, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    acknowledged_alerts: Mapped[list["Alert"]] = relationship(
        foreign_keys="Alert.acknowledged_by_id",
        back_populates="acknowledged_by",
    )


class SensorNode(TimestampMixin, Base):
    __tablename__ = "sensor_nodes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str] = mapped_column(String(220), nullable=False)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    status: Mapped[SensorStatus] = mapped_column(
        Enum(SensorStatus, name="sensor_status"),
        default=SensorStatus.active,
        nullable=False,
    )
    installed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    readings: Mapped[list["SensorReading"]] = relationship(back_populates="sensor", cascade="all, delete-orphan")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="sensor")


class SensorReading(TimestampMixin, Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        CheckConstraint("value >= 0", name="reading_value_non_negative"),
        UniqueConstraint("sensor_id", "parameter", "recorded_at", name="uq_reading_sensor_parameter_recorded_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor_nodes.id"), nullable=False, index=True)
    parameter: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    value: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    quality_flag: Mapped[str] = mapped_column(String(40), default="raw", nullable=False)

    sensor: Mapped["SensorNode"] = relationship(back_populates="readings")


class AlertThreshold(TimestampMixin, Base):
    __tablename__ = "alert_thresholds"
    __table_args__ = (UniqueConstraint("parameter", name="uq_alert_threshold_parameter"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    parameter: Mapped[str] = mapped_column(String(80), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    min_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    max_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    warning_min_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    warning_max_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class Alert(TimestampMixin, Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensor_nodes.id"), nullable=False, index=True)
    reading_id: Mapped[int | None] = mapped_column(ForeignKey("sensor_readings.id"))
    parameter: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(Enum(AlertSeverity, name="alert_severity"), nullable=False)
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, name="alert_status"),
        default=AlertStatus.active,
        nullable=False,
        index=True,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    acknowledged_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sensor: Mapped["SensorNode"] = relationship(back_populates="alerts")
    reading: Mapped["SensorReading | None"] = relationship()
    acknowledged_by: Mapped["User | None"] = relationship(
        foreign_keys=[acknowledged_by_id],
        back_populates="acknowledged_alerts",
    )


class Report(TimestampMixin, Base):
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    report_type: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[ReportStatus] = mapped_column(Enum(ReportStatus, name="report_status"), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(500))
    generated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    summary: Mapped[str | None] = mapped_column(Text)


class SystemLog(TimestampMixin, Base):
    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    level: Mapped[str] = mapped_column(String(20), nullable=False)
    event: Mapped[str] = mapped_column(String(120), nullable=False)
    detail: Mapped[str | None] = mapped_column(Text)
