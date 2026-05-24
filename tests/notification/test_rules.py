import unittest
from datetime import datetime, time, timedelta

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
    PatientPreference,
    QuietHoursWindow,
)
from notification_service.rules import (
    CheckContext,
    PreferenceRule,
    QuietHoursRule,
    ThrottleRule,
    DedupRule,
    EligibilityChain,
)


def _make_notification(pid="p1", ntype=NotificationType.REFILL_REMINDER,
                       payload=None, created_at=None):
    return Notification(
        notification_id="n1",
        patient_id=pid,
        notification_type=ntype,
        channel=Channel.SMS,
        payload=payload or {"msg": "test"},
        created_at=created_at or datetime.now(),
    )


class TestPreferenceRule(unittest.TestCase):
    def setUp(self):
        self.rule = PreferenceRule()

    def test_passes_when_no_preference_exists(self):
        ctx = CheckContext(
            notification=_make_notification(),
            preference=None,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_passes_when_notifications_allowed(self):
        pref = PatientPreference(patient_id="p1", allow_notifications=True)
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_rejects_when_globally_disabled(self):
        pref = PatientPreference(patient_id="p1", allow_notifications=False)
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.OPTED_OUT)

    def test_rejects_when_type_opted_out(self):
        pref = PatientPreference(
            patient_id="p1",
            opted_out_types={NotificationType.MARKETING},
        )
        ctx = CheckContext(
            notification=_make_notification(ntype=NotificationType.MARKETING),
            preference=pref,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.OPTED_OUT)

    def test_passes_for_non_opted_out_type(self):
        pref = PatientPreference(
            patient_id="p1",
            opted_out_types={NotificationType.MARKETING},
        )
        ctx = CheckContext(
            notification=_make_notification(ntype=NotificationType.REFILL_REMINDER),
            preference=pref,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)


class TestQuietHoursRule(unittest.TestCase):
    def setUp(self):
        self.rule = QuietHoursRule()

    def test_passes_when_no_quiet_hours(self):
        pref = PatientPreference(patient_id="p1")
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 14, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_passes_outside_quiet_hours(self):
        pref = PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(21, 0), end=time(8, 0)),
        )
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 14, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_rejects_during_quiet_hours(self):
        pref = PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(21, 0), end=time(8, 0)),
        )
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 23, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.QUIET_HOURS)

    def test_rejects_during_quiet_hours_crosses_midnight(self):
        pref = PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(22, 0), end=time(7, 0)),
        )
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 3, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.QUIET_HOURS)

    def test_passes_at_exact_end_boundary(self):
        pref = PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(21, 0), end=time(8, 0)),
        )
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 8, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_passes_when_no_preference(self):
        ctx = CheckContext(
            notification=_make_notification(),
            preference=None,
            current_time=datetime(2026, 1, 1, 23, 0),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)


class TestThrottleRule(unittest.TestCase):
    def setUp(self):
        self.rule = ThrottleRule(max_per_window=3, window_seconds=3600)

    def test_passes_when_no_recent_notifications(self):
        ctx = CheckContext(
            notification=_make_notification(),
            preference=None,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_passes_under_threshold(self):
        now = datetime.now()
        recent = [
            _make_notification(created_at=now - timedelta(minutes=10)),
            _make_notification(created_at=now - timedelta(minutes=20)),
        ]
        ctx = CheckContext(
            notification=_make_notification(created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_rejects_at_threshold(self):
        now = datetime.now()
        recent = [
            _make_notification(created_at=now - timedelta(minutes=10)),
            _make_notification(created_at=now - timedelta(minutes=20)),
            _make_notification(created_at=now - timedelta(minutes=30)),
        ]
        ctx = CheckContext(
            notification=_make_notification(created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.THROTTLED)

    def test_ignores_old_notifications_outside_window(self):
        now = datetime.now()
        recent = [
            _make_notification(created_at=now - timedelta(hours=2)),
            _make_notification(created_at=now - timedelta(hours=3)),
            _make_notification(created_at=now - timedelta(hours=4)),
        ]
        ctx = CheckContext(
            notification=_make_notification(created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_ignores_different_notification_type(self):
        now = datetime.now()
        recent = [
            _make_notification(ntype=NotificationType.MARKETING, created_at=now - timedelta(minutes=10)),
            _make_notification(ntype=NotificationType.MARKETING, created_at=now - timedelta(minutes=20)),
            _make_notification(ntype=NotificationType.MARKETING, created_at=now - timedelta(minutes=30)),
        ]
        ctx = CheckContext(
            notification=_make_notification(ntype=NotificationType.REFILL_REMINDER, created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)


class TestDedupRule(unittest.TestCase):
    def setUp(self):
        self.rule = DedupRule(window_seconds=300)

    def test_passes_no_recent_duplicates(self):
        ctx = CheckContext(
            notification=_make_notification(),
            preference=None,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_rejects_exact_duplicate(self):
        now = datetime.now()
        payload = {"msg": "Your refill is ready"}
        recent = [
            _make_notification(payload=payload, created_at=now - timedelta(seconds=60)),
        ]
        ctx = CheckContext(
            notification=_make_notification(payload=payload, created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.DEDUPED)

    def test_passes_different_payload(self):
        now = datetime.now()
        recent = [
            _make_notification(payload={"msg": "Message A"}, created_at=now - timedelta(seconds=60)),
        ]
        ctx = CheckContext(
            notification=_make_notification(payload={"msg": "Message B"}, created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)

    def test_passes_outside_window(self):
        now = datetime.now()
        payload = {"msg": "Same message"}
        recent = [
            _make_notification(payload=payload, created_at=now - timedelta(seconds=600)),
        ]
        ctx = CheckContext(
            notification=_make_notification(payload=payload, created_at=now),
            preference=None,
            current_time=now,
            recent_notifications=recent,
        )
        result = self.rule.check(ctx)
        self.assertTrue(result.passed)


class TestEligibilityChain(unittest.TestCase):
    def test_all_pass(self):
        pref = PatientPreference(patient_id="p1")
        chain = EligibilityChain([PreferenceRule(), QuietHoursRule()])
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 14, 0),
            recent_notifications=[],
        )
        result = chain.evaluate(ctx)
        self.assertTrue(result.passed)

    def test_first_rule_rejects(self):
        pref = PatientPreference(patient_id="p1", allow_notifications=False)
        chain = EligibilityChain([PreferenceRule(), QuietHoursRule()])
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 14, 0),
            recent_notifications=[],
        )
        result = chain.evaluate(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.OPTED_OUT)

    def test_second_rule_rejects(self):
        pref = PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(21, 0), end=time(8, 0)),
        )
        chain = EligibilityChain([PreferenceRule(), QuietHoursRule()])
        ctx = CheckContext(
            notification=_make_notification(),
            preference=pref,
            current_time=datetime(2026, 1, 1, 23, 0),
            recent_notifications=[],
        )
        result = chain.evaluate(ctx)
        self.assertFalse(result.passed)
        self.assertEqual(result.rejection_reason, NotificationStatus.QUIET_HOURS)

    def test_empty_chain_passes(self):
        chain = EligibilityChain([])
        ctx = CheckContext(
            notification=_make_notification(),
            preference=None,
            current_time=datetime.now(),
            recent_notifications=[],
        )
        result = chain.evaluate(ctx)
        self.assertTrue(result.passed)


if __name__ == "__main__":
    unittest.main()
