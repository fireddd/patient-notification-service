import unittest
from datetime import datetime

from notification_service.models import (
    Patient,
    PatientPreference,
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
    MetricEvent,
    MetricEventType,
)
from notification_service.dao import (
    InMemoryPatientDao,
    InMemoryPatientPreferenceDao,
    InMemoryNotificationDao,
    InMemoryMetricEventDao,
)


class TestInMemoryPatientDao(unittest.TestCase):
    def setUp(self):
        self.dao = InMemoryPatientDao()

    def test_save_and_get_by_id(self):
        patient = Patient(patient_id="p1", name="Alice")
        self.dao.save(patient)
        result = self.dao.get_by_id("p1")
        self.assertEqual(result.name, "Alice")

    def test_get_nonexistent_returns_none(self):
        self.assertIsNone(self.dao.get_by_id("nonexistent"))

    def test_get_all_returns_snapshot(self):
        self.dao.save(Patient(patient_id="p1", name="Alice"))
        self.dao.save(Patient(patient_id="p2", name="Bob"))
        snapshot = self.dao.get_all()
        self.assertEqual(len(snapshot), 2)
        snapshot.clear()
        self.assertEqual(len(self.dao.get_all()), 2)

    def test_save_overwrites_existing(self):
        self.dao.save(Patient(patient_id="p1", name="Alice"))
        self.dao.save(Patient(patient_id="p1", name="Alice Updated"))
        result = self.dao.get_by_id("p1")
        self.assertEqual(result.name, "Alice Updated")


class TestInMemoryPatientPreferenceDao(unittest.TestCase):
    def setUp(self):
        self.dao = InMemoryPatientPreferenceDao()

    def test_save_and_get_by_patient_id(self):
        pref = PatientPreference(patient_id="p1", preferred_channel=Channel.EMAIL)
        self.dao.save(pref)
        result = self.dao.get_by_patient_id("p1")
        self.assertEqual(result.preferred_channel, Channel.EMAIL)

    def test_get_nonexistent_returns_none(self):
        self.assertIsNone(self.dao.get_by_patient_id("nonexistent"))

    def test_save_overwrites_existing(self):
        self.dao.save(PatientPreference(patient_id="p1", preferred_channel=Channel.SMS))
        self.dao.save(PatientPreference(patient_id="p1", preferred_channel=Channel.PUSH))
        result = self.dao.get_by_patient_id("p1")
        self.assertEqual(result.preferred_channel, Channel.PUSH)


class TestInMemoryNotificationDao(unittest.TestCase):
    def setUp(self):
        self.dao = InMemoryNotificationDao()

    def _make_notification(self, nid="n1", pid="p1",
                           ntype=NotificationType.REFILL_REMINDER,
                           status=NotificationStatus.ACCEPTED):
        return Notification(
            notification_id=nid,
            patient_id=pid,
            notification_type=ntype,
            channel=Channel.SMS,
            payload={"msg": "test"},
            status=status,
        )

    def test_save_and_get_by_id(self):
        n = self._make_notification()
        self.dao.save(n)
        result = self.dao.get_by_id("n1")
        self.assertEqual(result.patient_id, "p1")

    def test_get_nonexistent_returns_none(self):
        self.assertIsNone(self.dao.get_by_id("nonexistent"))

    def test_get_by_patient_id(self):
        self.dao.save(self._make_notification(nid="n1", pid="p1"))
        self.dao.save(self._make_notification(nid="n2", pid="p1"))
        self.dao.save(self._make_notification(nid="n3", pid="p2"))
        result = self.dao.get_by_patient_id("p1")
        self.assertEqual(len(result), 2)

    def test_get_by_type(self):
        self.dao.save(self._make_notification(nid="n1", ntype=NotificationType.REFILL_REMINDER))
        self.dao.save(self._make_notification(nid="n2", ntype=NotificationType.MARKETING))
        self.dao.save(self._make_notification(nid="n3", ntype=NotificationType.REFILL_REMINDER))
        result = self.dao.get_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(len(result), 2)

    def test_get_all_returns_snapshot(self):
        self.dao.save(self._make_notification(nid="n1"))
        self.dao.save(self._make_notification(nid="n2"))
        snapshot = self.dao.get_all()
        self.assertEqual(len(snapshot), 2)
        snapshot.clear()
        self.assertEqual(len(self.dao.get_all()), 2)

    def test_update_status(self):
        n = self._make_notification()
        self.dao.save(n)
        before_update = n.updated_at
        self.dao.update_status("n1", NotificationStatus.SENT)
        result = self.dao.get_by_id("n1")
        self.assertEqual(result.status, NotificationStatus.SENT)
        self.assertGreaterEqual(result.updated_at, before_update)

    def test_update_status_not_found_raises(self):
        with self.assertRaises(ValueError):
            self.dao.update_status("nonexistent", NotificationStatus.SENT)


class TestInMemoryMetricEventDao(unittest.TestCase):
    def setUp(self):
        self.dao = InMemoryMetricEventDao()

    def _make_event(self, event_type=MetricEventType.SENT,
                    ntype=NotificationType.REFILL_REMINDER,
                    caller="pharmacy"):
        return MetricEvent(
            event_type=event_type,
            notification_type=ntype,
            caller=caller,
            patient_id="p1",
        )

    def test_record_and_get_all(self):
        self.dao.record(self._make_event())
        self.dao.record(self._make_event(event_type=MetricEventType.THROTTLED))
        result = self.dao.get_all()
        self.assertEqual(len(result), 2)

    def test_get_by_type(self):
        self.dao.record(self._make_event(ntype=NotificationType.REFILL_REMINDER))
        self.dao.record(self._make_event(ntype=NotificationType.MARKETING))
        self.dao.record(self._make_event(ntype=NotificationType.REFILL_REMINDER))
        result = self.dao.get_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(len(result), 2)

    def test_get_by_caller(self):
        self.dao.record(self._make_event(caller="pharmacy"))
        self.dao.record(self._make_event(caller="marketing_team"))
        self.dao.record(self._make_event(caller="pharmacy"))
        result = self.dao.get_by_caller("pharmacy")
        self.assertEqual(len(result), 2)

    def test_get_all_returns_snapshot(self):
        self.dao.record(self._make_event())
        snapshot = self.dao.get_all()
        snapshot.clear()
        self.assertEqual(len(self.dao.get_all()), 1)


if __name__ == "__main__":
    unittest.main()
