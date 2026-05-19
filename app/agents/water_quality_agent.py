from app.models import AlertSeverity, SensorReading


def recommend_action(reading: SensorReading, severity: AlertSeverity) -> str:
    if severity == AlertSeverity.critical:
        return (
            f"Dispatch a field technician to {reading.sensor.location}, "
            f"confirm {reading.parameter} with a manual sample, and notify operations."
        )
    return f"Monitor {reading.parameter} at {reading.sensor.location} and inspect the sensor if the trend continues."
