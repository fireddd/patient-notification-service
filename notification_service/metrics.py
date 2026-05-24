from notification_service.models import (
    MetricEvent,
    MetricEventType,
    Notification,
    NotificationType,
)
from notification_service.dao import MetricEventDao


class MetricsCollector:
    def __init__(self, metric_event_dao: MetricEventDao):
        self._dao = metric_event_dao

    def record(self, event_type: MetricEventType, notification: Notification) -> None:
        event = MetricEvent(
            event_type=event_type,
            notification_type=notification.notification_type,
            caller=notification.caller,
            patient_id=notification.patient_id,
        )
        self._dao.record(event)

    def get_counts_by_type(self, notification_type: NotificationType) -> dict[MetricEventType, int]:
        events = self._dao.get_by_type(notification_type)
        return self._aggregate(events)

    def get_counts_by_caller(self, caller: str) -> dict[MetricEventType, int]:
        events = self._dao.get_by_caller(caller)
        return self._aggregate(events)

    def get_all_counts(self) -> dict[MetricEventType, int]:
        events = self._dao.get_all()
        return self._aggregate(events)

    def _aggregate(self, events: list[MetricEvent]) -> dict[MetricEventType, int]:
        counts: dict[MetricEventType, int] = {}
        for event in events:
            counts[event.event_type] = counts.get(event.event_type, 0) + 1
        return counts
