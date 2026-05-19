from datetime import datetime, timezone


def build_report_summary(total_readings: int, active_alerts: int) -> str:
    generated_at = datetime.now(timezone.utc).isoformat()
    return (
        f"Generated at {generated_at}. "
        f"Readings reviewed: {total_readings}. Active alerts: {active_alerts}."
    )
