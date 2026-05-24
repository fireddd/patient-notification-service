import unittest
from datetime import datetime, time

from notification_service.models import (
    NotificationType,
    NotificationStatus,
    Channel,
    PatientPreference,
    QuietHoursWindow,
    MetricEventType,
)
from notification_service.facade import NotificationFacade, build_facade


class TestNotificationFacade(unittest.TestCase):
    def setUp(self):
        self.facade = build_facade(throttle_max=3, dedup_window=300)

    def test_full_happy_path(self):
        self.facade.register_patient("p1", "Alice")
        n = self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "Refill ready"})
        self.assertEqual(n.status, NotificationStatus.ACCEPTED)

        processed = self.facade.process_next(NotificationType.REFILL_REMINDER)
        self.assertIsNotNone(processed)

        sent = self.facade.send_next(NotificationType.REFILL_REMINDER)
        self.assertIsNotNone(sent)

        notifications = self.facade.get_notifications_by_patient("p1")
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0].status, NotificationStatus.SENT)

    def test_drain_pipeline_sends_all(self):
        self.facade.register_patient("p1", "Alice")
        for i in range(3):
            self.facade.accept_notification(
                "p1", NotificationType.REFILL_REMINDER,
                {"msg": f"Refill {i}"}, caller="pharmacy",
            )

        results = self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)
        self.assertTrue(len(results) > 0)

        notifications = self.facade.get_notifications_by_patient("p1")
        sent_count = sum(1 for n in notifications if n.status == NotificationStatus.SENT)
        self.assertEqual(sent_count, 3)

    def test_opt_out_blocks_send(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.set_patient_preferences(PatientPreference(
            patient_id="p1",
            opted_out_types={NotificationType.MARKETING},
        ))

        self.facade.accept_notification("p1", NotificationType.MARKETING, {"promo": "50% off"})
        self.facade.drain_pipeline(NotificationType.MARKETING)

        notifications = self.facade.get_notifications_by_patient("p1")
        self.assertEqual(notifications[0].status, NotificationStatus.OPTED_OUT)

    def test_quiet_hours_blocks_send(self):
        clock = lambda: datetime(2026, 1, 1, 23, 0)
        facade = build_facade(clock=clock)

        facade.register_patient("p1", "Alice")
        facade.set_patient_preferences(PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(22, 0), end=time(7, 0)),
        ))

        facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "Refill"})
        facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        notifications = facade.get_notifications_by_patient("p1")
        self.assertEqual(notifications[0].status, NotificationStatus.QUIET_HOURS)

    def test_throttle_blocks_excess(self):
        self.facade.register_patient("p1", "Alice")
        for i in range(4):
            self.facade.accept_notification(
                "p1", NotificationType.REFILL_REMINDER,
                {"msg": f"Refill {i}"}, caller="pharmacy",
            )

        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        notifications = self.facade.get_notifications_by_patient("p1")
        sent = [n for n in notifications if n.status == NotificationStatus.SENT]
        throttled = [n for n in notifications if n.status == NotificationStatus.THROTTLED]
        self.assertEqual(len(sent), 3)
        self.assertEqual(len(throttled), 1)

    def test_dedup_blocks_duplicate(self):
        self.facade.register_patient("p1", "Alice")
        payload = {"msg": "Your refill is ready"}
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, payload)
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, payload)

        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        notifications = self.facade.get_notifications_by_patient("p1")
        sent = [n for n in notifications if n.status == NotificationStatus.SENT]
        deduped = [n for n in notifications if n.status == NotificationStatus.DEDUPED]
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(deduped), 1)

    def test_different_types_are_independent(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "Refill"})
        self.facade.accept_notification("p1", NotificationType.MARKETING, {"promo": "Deal"})

        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)
        self.facade.drain_pipeline(NotificationType.MARKETING)

        notifications = self.facade.get_notifications_by_patient("p1")
        sent = [n for n in notifications if n.status == NotificationStatus.SENT]
        self.assertEqual(len(sent), 2)

    def test_default_channel_sms(self):
        n = self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.assertEqual(n.channel, Channel.SMS)

    def test_patient_preferences_email_channel(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.set_patient_preferences(PatientPreference(
            patient_id="p1", preferred_channel=Channel.EMAIL,
        ))
        n = self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.assertEqual(n.channel, Channel.EMAIL)

    def test_report_by_type(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "R1"})
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "R2"})
        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        report = self.facade.get_report_by_type(NotificationType.REFILL_REMINDER)
        self.assertEqual(report.get(MetricEventType.ACCEPTED, 0), 2)
        self.assertEqual(report.get(MetricEventType.SENT, 0), 2)

    def test_report_by_caller(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "R1"}, caller="pharmacy")
        self.facade.accept_notification("p1", NotificationType.MARKETING, {"promo": "Deal"}, caller="marketing")
        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)
        self.facade.drain_pipeline(NotificationType.MARKETING)

        pharmacy_report = self.facade.get_report_by_caller("pharmacy")
        self.assertEqual(pharmacy_report.get(MetricEventType.ACCEPTED, 0), 1)
        self.assertEqual(pharmacy_report.get(MetricEventType.SENT, 0), 1)

        marketing_report = self.facade.get_report_by_caller("marketing")
        self.assertEqual(marketing_report.get(MetricEventType.ACCEPTED, 0), 1)

    def test_summary_report(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "R1"})
        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        report = self.facade.get_summary_report()
        self.assertEqual(report.get(MetricEventType.ACCEPTED, 0), 1)
        self.assertEqual(report.get(MetricEventType.SENT, 0), 1)

    def test_get_notifications_by_patient(self):
        self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {})
        self.facade.accept_notification("p2", NotificationType.REFILL_REMINDER, {})
        result = self.facade.get_notifications_by_patient("p1")
        self.assertEqual(len(result), 1)

    def test_accept_without_registered_patient(self):
        n = self.facade.accept_notification("unregistered", NotificationType.REFILL_REMINDER, {"msg": "hi"})
        self.assertEqual(n.channel, Channel.SMS)
        self.assertEqual(n.status, NotificationStatus.ACCEPTED)

    def test_multiple_patients_independent(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.register_patient("p2", "Bob")
        self.facade.set_patient_preferences(PatientPreference(
            patient_id="p1", preferred_channel=Channel.EMAIL,
        ))
        self.facade.set_patient_preferences(PatientPreference(
            patient_id="p2", preferred_channel=Channel.PUSH,
        ))

        n1 = self.facade.accept_notification("p1", NotificationType.REFILL_REMINDER, {"msg": "R1"})
        n2 = self.facade.accept_notification("p2", NotificationType.REFILL_REMINDER, {"msg": "R2"})
        self.assertEqual(n1.channel, Channel.EMAIL)
        self.assertEqual(n2.channel, Channel.PUSH)

        self.facade.drain_pipeline(NotificationType.REFILL_REMINDER)

        all_notifs = self.facade.get_all_notifications()
        sent = [n for n in all_notifs if n.status == NotificationStatus.SENT]
        self.assertEqual(len(sent), 2)

    def test_get_patient_preferences(self):
        self.facade.register_patient("p1", "Alice")
        self.facade.set_patient_preferences(PatientPreference(
            patient_id="p1", preferred_channel=Channel.EMAIL,
        ))
        pref = self.facade.get_patient_preferences("p1")
        self.assertEqual(pref.preferred_channel, Channel.EMAIL)

    def test_get_patient_preferences_none(self):
        self.assertIsNone(self.facade.get_patient_preferences("unknown"))


if __name__ == "__main__":
    unittest.main()
