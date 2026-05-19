from app.models import Alert, SensorReading
from app.tools.notifications import queue_alert_notification
from app.tools.thresholds import compare_threshold
from app.agents.water_quality_agent import recommend_action


def process_reading(reading: SensorReading, thresholds_by_parameter: dict[str, object]) -> list[Alert]:
    threshold = thresholds_by_parameter.get(reading.parameter)
    if threshold is None:
        return []

    severity = compare_threshold(reading.value, threshold)
    if severity is None:
        return []

    recommendation = recommend_action(reading, severity)
    alert = Alert(
        sensor_id=reading.sensor_id,
        reading_id=reading.id,
        parameter=reading.parameter,
        severity=severity,
        message=(
            f"{reading.parameter} reading {reading.value} {reading.unit} "
            f"at {reading.sensor.name} is outside configured limits. {recommendation}"
        ),
    )
    return [alert]
