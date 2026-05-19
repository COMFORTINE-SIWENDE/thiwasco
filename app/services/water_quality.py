from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.models import (
    Alert,
    AlertStatus,
    AlertThreshold,
    Report,
    ReportStatus,
    SensorNode,
    SensorReading,
    SensorStatus,
    SystemLog,
    User,
    UserRole,
)
from app.nodes.pipeline import process_reading
from app.security import hash_password, verify_password
from app.tools.notifications import queue_alert_notification
from app.tools.reports import build_report_summary
from app.tools.validation import ValidationError, decimal_value, parse_timestamp, require_fields


class NotFoundError(LookupError):
    pass


class ConflictError(ValueError):
    pass


class AuthError(PermissionError):
    pass


def model_dict(obj: Any) -> dict[str, Any]:
    data = {}
    for column in obj.__table__.columns:
        value = getattr(obj, column.name)
        if hasattr(value, "value"):
            value = value.value
        elif isinstance(value, Decimal):
            value = float(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        data[column.name] = value
    return data


class WaterQualityService:
    def __init__(self, db: Session):
        self.db = db

    def login(self, email: str, password: str) -> User:
        user = self.db.scalar(select(User).where(User.email == email.lower(), User.is_active.is_(True)))
        if user is None or not verify_password(password, user.password_hash):
            raise AuthError("Invalid email or password")
        return user

    def current_user(self, user_id: int) -> User:
        user = self.db.get(User, user_id)
        if user is None or not user.is_active:
            raise AuthError("User is not active")
        return user

    def setup_required(self) -> bool:
        return (self.db.scalar(select(func.count(User.id))) or 0) == 0

    def create_first_admin(self, payload: dict[str, Any]) -> User:
        if not self.setup_required():
            raise ConflictError("Initial admin has already been created")
        payload = payload | {"role": UserRole.admin.value, "is_active": True}
        return self.create_user(payload)

    def create_user(self, payload: dict[str, Any]) -> User:
        require_fields(payload, ["full_name", "email", "password"])
        user = User(
            full_name=payload["full_name"],
            email=payload["email"].lower(),
            password_hash=hash_password(payload["password"]),
            role=UserRole(payload.get("role", UserRole.operator.value)),
            is_active=bool(payload.get("is_active", True)),
        )
        self.db.add(user)
        self._commit_or_conflict("User email already exists")
        self.db.refresh(user)
        return user

    def list_users(self) -> list[User]:
        return list(self.db.scalars(select(User).order_by(User.created_at.desc())))

    def delete_user(self, user_id: int) -> None:
        user = self.db.get(User, user_id)
        if user is None:
            raise NotFoundError("User not found")
        user.is_active = False
        self.db.commit()

    def list_sensors(self) -> list[SensorNode]:
        return list(self.db.scalars(select(SensorNode).order_by(SensorNode.name)))

    def get_sensor(self, sensor_id: int) -> SensorNode:
        sensor = self.db.get(SensorNode, sensor_id)
        if sensor is None:
            raise NotFoundError("Sensor not found")
        return sensor

    def update_sensor_status(self, sensor_id: int, status: str) -> SensorNode:
        sensor = self.get_sensor(sensor_id)
        sensor.status = SensorStatus(status)
        self.db.commit()
        self.db.refresh(sensor)
        return sensor

    def ingest_sensor_data(self, payload: dict[str, Any]) -> dict[str, Any]:
        require_fields(payload, ["sensor_code", "readings"])
        sensor = self.db.scalar(select(SensorNode).where(SensorNode.code == payload["sensor_code"]))
        if sensor is None:
            sensor = SensorNode(
                code=payload["sensor_code"],
                name=payload.get("sensor_name", payload["sensor_code"]),
                location=payload.get("location", "Unknown"),
                latitude=decimal_value(payload["latitude"], "latitude") if payload.get("latitude") is not None else None,
                longitude=decimal_value(payload["longitude"], "longitude") if payload.get("longitude") is not None else None,
            )
            self.db.add(sensor)
            self.db.flush()

        readings = []
        recorded_at = parse_timestamp(payload.get("recorded_at"))
        for item in payload["readings"]:
            require_fields(item, ["parameter", "value", "unit"])
            reading = SensorReading(
                sensor_id=sensor.id,
                parameter=str(item["parameter"]).lower(),
                value=decimal_value(item["value"]),
                unit=item["unit"],
                recorded_at=parse_timestamp(item.get("recorded_at")) if item.get("recorded_at") else recorded_at,
                quality_flag=item.get("quality_flag", "raw"),
            )
            self.db.add(reading)
            readings.append(reading)

        self.db.flush()
        thresholds = {
            threshold.parameter: threshold
            for threshold in self.db.scalars(select(AlertThreshold).where(AlertThreshold.is_active.is_(True)))
        }
        alerts = []
        for reading in readings:
            reading.sensor = sensor
            for alert in process_reading(reading, thresholds):
                self.db.add(alert)
                self.db.flush()
                self.db.add(queue_alert_notification(alert))
                alerts.append(alert)

        self.db.commit()
        return {"sensor": model_dict(sensor), "readings": [model_dict(r) for r in readings], "alerts": [model_dict(a) for a in alerts]}

    def sensor_readings(self, sensor_id: int, limit: int = 100) -> list[SensorReading]:
        self.get_sensor(sensor_id)
        statement = (
            select(SensorReading)
            .where(SensorReading.sensor_id == sensor_id)
            .order_by(desc(SensorReading.recorded_at))
            .limit(limit)
        )
        return list(self.db.scalars(statement))

    def current_readings(self) -> list[dict[str, Any]]:
        latest_at = (
            select(SensorReading.sensor_id, SensorReading.parameter, func.max(SensorReading.recorded_at).label("recorded_at"))
            .group_by(SensorReading.sensor_id, SensorReading.parameter)
            .subquery()
        )
        statement = (
            select(SensorReading)
            .join(
                latest_at,
                (SensorReading.sensor_id == latest_at.c.sensor_id)
                & (SensorReading.parameter == latest_at.c.parameter)
                & (SensorReading.recorded_at == latest_at.c.recorded_at),
            )
            .options(selectinload(SensorReading.sensor))
            .order_by(SensorReading.sensor_id, SensorReading.parameter)
        )
        return [model_dict(reading) | {"sensor": model_dict(reading.sensor)} for reading in self.db.scalars(statement)]

    def list_thresholds(self) -> list[AlertThreshold]:
        return list(self.db.scalars(select(AlertThreshold).order_by(AlertThreshold.parameter)))

    def update_thresholds(self, payload: dict[str, Any]) -> list[AlertThreshold]:
        rows = payload.get("thresholds", payload if isinstance(payload, list) else [])
        updated = []
        for item in rows:
            require_fields(item, ["parameter", "unit"])
            parameter = item["parameter"].lower()
            threshold = self.db.scalar(select(AlertThreshold).where(AlertThreshold.parameter == parameter))
            if threshold is None:
                threshold = AlertThreshold(parameter=parameter, unit=item["unit"])
                self.db.add(threshold)
            threshold.unit = item["unit"]
            for field in ["min_value", "max_value", "warning_min_value", "warning_max_value"]:
                setattr(threshold, field, decimal_value(item[field], field) if item.get(field) is not None else None)
            threshold.is_active = bool(item.get("is_active", True))
            updated.append(threshold)
        self.db.commit()
        return updated

    def list_alerts(self, active_only: bool = False) -> list[Alert]:
        statement = select(Alert).order_by(desc(Alert.created_at))
        if active_only:
            statement = statement.where(Alert.status == AlertStatus.active)
        return list(self.db.scalars(statement))

    def get_alert(self, alert_id: int) -> Alert:
        alert = self.db.get(Alert, alert_id)
        if alert is None:
            raise NotFoundError("Alert not found")
        return alert

    def acknowledge_alert(self, alert_id: int, user_id: int | None = None) -> Alert:
        alert = self.get_alert(alert_id)
        alert.status = AlertStatus.acknowledged
        alert.acknowledged_by_id = user_id
        alert.acknowledged_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(alert)
        return alert

    def resolve_alert(self, alert_id: int) -> Alert:
        alert = self.get_alert(alert_id)
        alert.status = AlertStatus.resolved
        alert.resolved_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(alert)
        return alert

    def alert_stats(self) -> dict[str, int]:
        rows = self.db.execute(select(Alert.status, func.count(Alert.id)).group_by(Alert.status)).all()
        return {status.value: count for status, count in rows}

    def monitoring_history(self, limit: int = 500) -> list[SensorReading]:
        return list(self.db.scalars(select(SensorReading).order_by(desc(SensorReading.recorded_at)).limit(limit)))

    def list_reports(self) -> list[Report]:
        return list(self.db.scalars(select(Report).order_by(desc(Report.created_at))))

    def get_report(self, report_id: int) -> Report:
        report = self.db.get(Report, report_id)
        if report is None:
            raise NotFoundError("Report not found")
        return report

    def generate_report(self, payload: dict[str, Any], user_id: int | None = None) -> Report:
        total_readings = self.db.scalar(select(func.count(SensorReading.id))) or 0
        active_alerts = self.db.scalar(select(func.count(Alert.id)).where(Alert.status == AlertStatus.active)) or 0
        report = Report(
            title=payload.get("title", "Water Quality Monitoring Report"),
            report_type=payload.get("report_type", "summary"),
            status=ReportStatus.generated,
            generated_by_id=user_id,
            summary=build_report_summary(total_readings, active_alerts),
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def delete_report(self, report_id: int) -> None:
        report = self.db.get(Report, report_id)
        if report is None:
            raise NotFoundError("Report not found")
        self.db.delete(report)
        self.db.commit()

    def health(self) -> dict[str, Any]:
        self.db.execute(select(1))
        return {"database": "ok", "service": "ok"}

    def _commit_or_conflict(self, detail: str) -> None:
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            raise ConflictError(detail) from exc
