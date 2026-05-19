from decimal import Decimal

from app.models import AlertSeverity, AlertThreshold


def compare_threshold(value: Decimal, threshold: AlertThreshold) -> AlertSeverity | None:
    if not threshold.is_active:
        return None
    if threshold.min_value is not None and value < threshold.min_value:
        return AlertSeverity.critical
    if threshold.max_value is not None and value > threshold.max_value:
        return AlertSeverity.critical
    if threshold.warning_min_value is not None and value < threshold.warning_min_value:
        return AlertSeverity.warning
    if threshold.warning_max_value is not None and value > threshold.warning_max_value:
        return AlertSeverity.warning
    return None
