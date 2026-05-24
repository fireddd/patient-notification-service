import unittest
from datetime import time, datetime

from notification_service.models import (
    Channel,
    NotificationType,
    NotificationStatus,
    MetricEventType,
    Patient,
    QuietHoursWindow,
    PatientPreference,
    Notification,
    MetricEvent,
)


class TestChannelEnum(unittest.TestCase):
    def test_values(self):
        self.assertEqual(Channel.SMS.value, "sms")
        self.assertEqual(Channel.EMAIL.value, "email")
        self.assertEqual(Channel.PUSH.value, "push")

    def test_member_count(self):
        self.assertEqual(len(Channel), 3)


class TestNotificationTypeEnum(unittest.TestCase):
    def test_values(self):
        self.assertEqual(NotificationType.REFILL_REMINDER.value, "refill_reminder")
        self.assertEqual(NotificationType.DELAY_ALERT.value, "delay_alert")
        self.assertEqual(NotificationType.PRIOR_AUTH_UPDATE.value, "prior_auth_update")
        self.assertEqual(NotificationType.ORDER_READY.value, "order_ready")
        self.assertEqual(NotificationType.MARKETING.value, "marketing")

    def test_member_count(self):
        self.assertEqual(len(NotificationType), 5)


class TestNotificationStatusEnum(unittest.TestCase):
    def test_values(self):
        expected = [
            "accepted", "processing", "opted_out", "quiet_hours",
            "throttled", "deduped", "ready_to_send", "sending", "sent", "failed",
        ]
        actual = [s.value for s in NotificationStatus]
        self.assertEqual(actual, expected)

    def test_member_count(self):
        self.assertEqual(len(NotificationStatus), 10)


class TestMetricEventTypeEnum(unittest.TestCase):
    def test_values(self):
        expected = [
            "accepted", "sent", "opted_out", "quiet_hours",
            "throttled", "deduped", "failed",
        ]
        actual = [e.value for e in MetricEventType]
        self.assertEqual(actual, expected)

    def test_member_count(self):
        self.assertEqual(len(MetricEventType), 7)


class TestPatient(unittest.TestCase):
    def test_creation(self):
        p = Patient(patient_id="p1", name="Alice")
        self.assertEqual(p.patient_id, "p1")
        self.assertEqual(p.name, "Alice")


class TestQuietHoursWindow(unittest.TestCase):
    def test_creation(self):
        window = QuietHoursWindow(start=time(21, 0), end=time(8, 0))
        self.assertEqual(window.start, time(21, 0))
        self.assertEqual(window.end, time(8, 0))


class TestPatientPreference(unittest.TestCase):
    def test_defaults(self):
        pref = PatientPreference(patient_id="p1")
        self.assertTrue(pref.allow_notifications)
        self.assertEqual(pref.preferred_channel, Channel.SMS)
        self.assertIsNone(pref.quiet_hours)
        self.assertEqual(pref.opted_out_types, set())

    def test_with_opt_outs(self):
        pref = PatientPreference(
            patient_id="p1",
            opted_out_types={NotificationType.MARKETING},
        )
        self.assertIn(NotificationType.MARKETING, pref.opted_out_types)
        self.assertNotIn(NotificationType.REFILL_REMINDER, pref.opted_out_types)

    def test_with_quiet_hours(self):
        window = QuietHoursWindow(start=time(22, 0), end=time(7, 0))
        pref = PatientPreference(patient_id="p1", quiet_hours=window)
        self.assertEqual(pref.quiet_hours.start, time(22, 0))
        self.assertEqual(pref.quiet_hours.end, time(7, 0))

    def test_with_email_channel(self):
        pref = PatientPreference(patient_id="p1", preferred_channel=Channel.EMAIL)
        self.assertEqual(pref.preferred_channel, Channel.EMAIL)


class TestNotification(unittest.TestCase):
    def test_creation_defaults(self):
        n = Notification(
            notification_id="n1",
            patient_id="p1",
            notification_type=NotificationType.REFILL_REMINDER,
            channel=Channel.SMS,
            payload={"message": "Your refill is ready"},
        )
        self.assertEqual(n.notification_id, "n1")
        self.assertEqual(n.status, NotificationStatus.ACCEPTED)
        self.assertEqual(n.caller, "")
        self.assertIsNotNone(n.created_at)
        self.assertIsNotNone(n.updated_at)

    def test_creation_with_all_fields(self):
        now = datetime(2026, 1, 1, 12, 0)
        n = Notification(
            notification_id="n1",
            patient_id="p1",
            notification_type=NotificationType.MARKETING,
            channel=Channel.EMAIL,
            payload={"promo": "50% off"},
            status=NotificationStatus.SENT,
            caller="marketing_team",
            created_at=now,
            updated_at=now,
        )
        self.assertEqual(n.notification_type, NotificationType.MARKETING)
        self.assertEqual(n.channel, Channel.EMAIL)
        self.assertEqual(n.status, NotificationStatus.SENT)
        self.assertEqual(n.caller, "marketing_team")
        self.assertEqual(n.created_at, now)

    def test_status_mutation(self):
        n = Notification(
            notification_id="n1",
            patient_id="p1",
            notification_type=NotificationType.REFILL_REMINDER,
            channel=Channel.SMS,
            payload={},
        )
        n.status = NotificationStatus.SENT
        self.assertEqual(n.status, NotificationStatus.SENT)


class TestMetricEvent(unittest.TestCase):
    def test_creation(self):
        event = MetricEvent(
            event_type=MetricEventType.SENT,
            notification_type=NotificationType.REFILL_REMINDER,
            caller="pharmacy_system",
            patient_id="p1",
        )
        self.assertEqual(event.event_type, MetricEventType.SENT)
        self.assertEqual(event.notification_type, NotificationType.REFILL_REMINDER)
        self.assertEqual(event.caller, "pharmacy_system")
        self.assertEqual(event.patient_id, "p1")
        self.assertIsNotNone(event.timestamp)

    def test_timestamp_auto_populated(self):
        e1 = MetricEvent(
            event_type=MetricEventType.ACCEPTED,
            notification_type=NotificationType.MARKETING,
            caller="marketing",
            patient_id="p2",
        )
        self.assertIsInstance(e1.timestamp, datetime)


if __name__ == "__main__":
    unittest.main()
