import unittest

from notification_service.models import (
    NotificationType,
    NotificationStatus,
    Channel,
    PatientPreference,
    MetricEventType,
)
from notification_service.dao import (
    InMemoryPatientDao,
    InMemoryPatientPreferenceDao,
    InMemoryNotificationDao,
    InMemoryMetricEventDao,
)
from notification_service.queue import PartitionedQueue
from notification_service.metrics import MetricsCollector
from notification_service.service import PatientService, NotificationService, QueryService


class TestPatientService(unittest.TestCase):
    def setUp(self):
        self.patient_dao = InMemoryPatientDao()
        self.preference_dao = InMemoryPatientPreferenceDao()
        self.service = PatientService(self.patient_dao, self.preference_dao)

    def test_register_and_get_patient(self):
        patient = self.service.register_patient("p1", "Alice")
        self.assertEqual(patient.patient_id, "p1")
        result = self.service.get_patient("p1")
        self.assertEqual(result.name, "Alice")

    def test_get_nonexistent_raises(self):
        with self.assertRaises(ValueError):
            self.service.get_patient("nonexistent")

    def test_set_and_get_preferences(self):
        pref = PatientPreference(patient_id="p1", preferred_channel=Channel.EMAIL)
        self.service.set_preferences(pref)
        result = self.service.get_preferences("p1")
        self.assertEqual(result.preferred_channel, Channel.EMAIL)

    def test_get_preferences_returns_none_when_unset(self):
        self.assertIsNone(self.service.get_preferences("p1"))


class TestNotificationService(unittest.TestCase):
    def setUp(self):
        self.notification_dao = InMemoryNotificationDao()
        self.preference_dao = InMemoryPatientPreferenceDao()
        self.processing_queue = PartitionedQueue()
        self.metric_dao = InMemoryMetricEventDao()
        self.metrics = MetricsCollector(self.metric_dao)
        self.service = NotificationService(
            self.notification_dao,
            self.preference_dao,
            self.processing_queue,
            self.metrics,
        )

    def test_accept_returns_notification(self):
        n = self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "hi"})
        self.assertIsNotNone(n.notification_id)
        self.assertEqual(n.patient_id, "p1")
        self.assertEqual(n.notification_type, NotificationType.REFILL_REMINDER)
        self.assertEqual(n.status, NotificationStatus.ACCEPTED)

    def test_accept_uses_preferred_channel(self):
        self.preference_dao.save(
            PatientPreference(patient_id="p1", preferred_channel=Channel.EMAIL)
        )
        n = self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.assertEqual(n.channel, Channel.EMAIL)

    def test_accept_defaults_to_sms(self):
        n = self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.assertEqual(n.channel, Channel.SMS)

    def test_accept_persists_to_dao(self):
        n = self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        result = self.notification_dao.get_by_id(n.notification_id)
        self.assertIsNotNone(result)
        self.assertEqual(result.patient_id, "p1")

    def test_accept_pushes_to_processing_queue(self):
        self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.assertEqual(self.processing_queue.size(NotificationType.REFILL_REMINDER), 1)

    def test_accept_records_accepted_metric(self):
        self.service.accept_notification("p1", NotificationType.REFILL_REMINDER, {}, caller="pharmacy")
        events = self.metric_dao.get_all()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, MetricEventType.ACCEPTED)
        self.assertEqual(events[0].caller, "pharmacy")

    def test_accept_with_caller(self):
        n = self.service.accept_notification("p1", NotificationType.MARKETING, {}, caller="marketing_team")
        self.assertEqual(n.caller, "marketing_team")


class TestQueryService(unittest.TestCase):
    def setUp(self):
        self.notification_dao = InMemoryNotificationDao()
        self.metric_dao = InMemoryMetricEventDao()
        self.metrics = MetricsCollector(self.metric_dao)
        self.preference_dao = InMemoryPatientPreferenceDao()
        self.processing_queue = PartitionedQueue()
        self.notification_service = NotificationService(
            self.notification_dao, self.preference_dao,
            self.processing_queue, self.metrics,
        )
        self.query_service = QueryService(self.notification_dao, self.metrics)

    def test_get_notifications_by_patient(self):
        self.notification_service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.notification_service.accept_notification("p1", NotificationType.MARKETING, {})
        self.notification_service.accept_notification("p2", NotificationType.REFILL_REMINDER, {})
        result = self.query_service.get_notifications_by_patient("p1")
        self.assertEqual(len(result), 2)

    def test_get_notifications_by_type(self):
        self.notification_service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.notification_service.accept_notification("p2", NotificationType.MARKETING, {})
        result = self.query_service.get_notifications_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(len(result), 1)

    def test_get_report_by_type(self):
        self.notification_service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        report = self.query_service.get_report_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(report.get(MetricEventType.ACCEPTED, 0), 1)

    def test_get_report_by_caller(self):
        self.notification_service.accept_notification("p1", NotificationType.REFILL_REMINDER, {}, caller="pharmacy")
        report = self.query_service.get_report_by_caller("pharmacy")
        self.assertEqual(report.get(MetricEventType.ACCEPTED, 0), 1)

    def test_get_summary_report(self):
        self.notification_service.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.notification_service.accept_notification("p2", NotificationType.MARKETING, {})
        report = self.query_service.get_summary_report()
        self.assertEqual(report.get(MetricEventType.ACCEPTED, 0), 2)


if __name__ == "__main__":
    unittest.main()
