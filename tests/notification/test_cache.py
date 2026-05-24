import unittest
from datetime import datetime, timedelta

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
)
from notification_service.cache import NotificationCache


def _make_notification(nid="n1", pid="p1",
                       ntype=NotificationType.REFILL_REMINDER,
                       created_at=None):
    return Notification(
        notification_id=nid,
        patient_id=pid,
        notification_type=ntype,
        channel=Channel.SMS,
        payload={"msg": "test"},
        created_at=created_at or datetime.now(),
    )


class TestNotificationCache(unittest.TestCase):
    def setUp(self):
        self.cache = NotificationCache(default_ttl_seconds=3600)

    def test_set_and_get(self):
        n = _make_notification()
        self.cache.set(n)
        result = self.cache.get("n1")
        self.assertEqual(result.notification_id, "n1")

    def test_get_nonexistent_returns_none(self):
        self.assertIsNone(self.cache.get("nonexistent"))

    def test_get_recent_for_patient(self):
        now = datetime.now()
        self.cache.set(_make_notification(nid="n1", pid="p1", created_at=now - timedelta(seconds=60)))
        self.cache.set(_make_notification(nid="n2", pid="p1", created_at=now - timedelta(seconds=120)))
        result = self.cache.get_recent_for_patient("p1", NotificationType.REFILL_REMINDER, 300)
        self.assertEqual(len(result), 2)

    def test_get_recent_excludes_different_patient(self):
        now = datetime.now()
        self.cache.set(_make_notification(nid="n1", pid="p1", created_at=now))
        self.cache.set(_make_notification(nid="n2", pid="p2", created_at=now))
        result = self.cache.get_recent_for_patient("p1", NotificationType.REFILL_REMINDER, 300)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].patient_id, "p1")

    def test_get_recent_excludes_old_entries(self):
        now = datetime.now()
        self.cache.set(_make_notification(nid="n1", pid="p1", created_at=now - timedelta(seconds=600)))
        self.cache.set(_make_notification(nid="n2", pid="p1", created_at=now - timedelta(seconds=60)))
        result = self.cache.get_recent_for_patient("p1", NotificationType.REFILL_REMINDER, 300)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].notification_id, "n2")

    def test_get_recent_excludes_different_type(self):
        now = datetime.now()
        self.cache.set(_make_notification(nid="n1", pid="p1", ntype=NotificationType.REFILL_REMINDER, created_at=now))
        self.cache.set(_make_notification(nid="n2", pid="p1", ntype=NotificationType.MARKETING, created_at=now))
        result = self.cache.get_recent_for_patient("p1", NotificationType.REFILL_REMINDER, 300)
        self.assertEqual(len(result), 1)

    def test_delete(self):
        self.cache.set(_make_notification())
        self.assertTrue(self.cache.delete("n1"))
        self.assertIsNone(self.cache.get("n1"))

    def test_delete_nonexistent(self):
        self.assertFalse(self.cache.delete("nonexistent"))

    def test_expired_entries_not_returned(self):
        cache = NotificationCache(default_ttl_seconds=0)
        cache.set(_make_notification())
        self.assertIsNone(cache.get("n1"))

    def test_size(self):
        self.assertEqual(self.cache.size(), 0)
        self.cache.set(_make_notification(nid="n1"))
        self.cache.set(_make_notification(nid="n2"))
        self.assertEqual(self.cache.size(), 2)


if __name__ == "__main__":
    unittest.main()
