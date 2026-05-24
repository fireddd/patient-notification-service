import unittest

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
    MetricEventType,
)
from notification_service.dao import InMemoryMetricEventDao
from notification_service.metrics import MetricsCollector


def _make_notification(ntype=NotificationType.REFILL_REMINDER, caller="pharmacy"):
    return Notification(
        notification_id="n1",
        patient_id="p1",
        notification_type=ntype,
        channel=Channel.SMS,
        payload={},
        caller=caller,
    )


class TestMetricsCollector(unittest.TestCase):
    def setUp(self):
        self.dao = InMemoryMetricEventDao()
        self.metrics = MetricsCollector(self.dao)

    def test_record_and_get_all_counts(self):
        self.metrics.record(MetricEventType.SENT, _make_notification())
        self.metrics.record(MetricEventType.SENT, _make_notification())
        self.metrics.record(MetricEventType.THROTTLED, _make_notification())
        counts = self.metrics.get_all_counts()
        self.assertEqual(counts[MetricEventType.SENT], 2)
        self.assertEqual(counts[MetricEventType.THROTTLED], 1)

    def test_get_counts_by_type(self):
        self.metrics.record(MetricEventType.SENT, _make_notification(ntype=NotificationType.REFILL_REMINDER))
        self.metrics.record(MetricEventType.SENT, _make_notification(ntype=NotificationType.MARKETING))
        counts = self.metrics.get_counts_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(counts.get(MetricEventType.SENT, 0), 1)

    def test_get_counts_by_caller(self):
        self.metrics.record(MetricEventType.SENT, _make_notification(caller="pharmacy"))
        self.metrics.record(MetricEventType.SENT, _make_notification(caller="marketing_team"))
        self.metrics.record(MetricEventType.THROTTLED, _make_notification(caller="pharmacy"))
        counts = self.metrics.get_counts_by_caller("pharmacy")
        self.assertEqual(counts[MetricEventType.SENT], 1)
        self.assertEqual(counts[MetricEventType.THROTTLED], 1)

    def test_empty_returns_empty_dict(self):
        counts = self.metrics.get_all_counts()
        self.assertEqual(counts, {})


if __name__ == "__main__":
    unittest.main()
