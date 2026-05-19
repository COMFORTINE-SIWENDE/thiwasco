from app.models import Alert, SystemLog


def queue_alert_notification(alert: Alert) -> SystemLog:
    return SystemLog(
        level="warning" if alert.severity.value == "warning" else "critical",
        event="alert.notification_queued",
        detail=f"{alert.severity.value.upper()} alert #{alert.id}: {alert.message}",
    )
