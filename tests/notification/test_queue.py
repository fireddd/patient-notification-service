import unittest

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
)
from notification_service.queue import InMemoryQueue, PartitionedQueue


def _make_notification(nid="n1", ntype=NotificationType.REFILL_REMINDER):
    return Notification(
        notification_id=nid,
        patient_id="p1",
        notification_type=ntype,
        channel=Channel.SMS,
        payload={"msg": "test"},
    )


class TestInMemoryQueue(unittest.TestCase):
    def setUp(self):
        self.queue = InMemoryQueue()

    def test_push_and_take(self):
        n = _make_notification()
        self.queue.push(n)
        result = self.queue.take()
        self.assertEqual(result.notification_id, "n1")

    def test_take_empty_returns_none(self):
        self.assertIsNone(self.queue.take())

    def test_fifo_order(self):
        self.queue.push(_make_notification(nid="a"))
        self.queue.push(_make_notification(nid="b"))
        self.queue.push(_make_notification(nid="c"))
        self.assertEqual(self.queue.take().notification_id, "a")
        self.assertEqual(self.queue.take().notification_id, "b")
        self.assertEqual(self.queue.take().notification_id, "c")

    def test_peek_does_not_remove(self):
        self.queue.push(_make_notification(nid="a"))
        peeked = self.queue.peek()
        self.assertEqual(peeked.notification_id, "a")
        taken = self.queue.take()
        self.assertEqual(taken.notification_id, "a")

    def test_size(self):
        self.assertEqual(self.queue.size(), 0)
        self.queue.push(_make_notification(nid="a"))
        self.queue.push(_make_notification(nid="b"))
        self.assertEqual(self.queue.size(), 2)
        self.queue.take()
        self.assertEqual(self.queue.size(), 1)

    def test_is_empty(self):
        self.assertTrue(self.queue.is_empty())
        self.queue.push(_make_notification())
        self.assertFalse(self.queue.is_empty())


class TestPartitionedQueue(unittest.TestCase):
    def setUp(self):
        self.queue = PartitionedQueue()

    def test_separates_types(self):
        self.queue.push(_make_notification(nid="r1", ntype=NotificationType.REFILL_REMINDER))
        self.queue.push(_make_notification(nid="m1", ntype=NotificationType.MARKETING))
        r = self.queue.take(NotificationType.REFILL_REMINDER)
        self.assertEqual(r.notification_id, "r1")
        m = self.queue.take(NotificationType.MARKETING)
        self.assertEqual(m.notification_id, "m1")

    def test_take_from_empty_partition(self):
        self.queue.push(_make_notification(ntype=NotificationType.REFILL_REMINDER))
        self.assertIsNone(self.queue.take(NotificationType.MARKETING))

    def test_total_size(self):
        self.queue.push(_make_notification(nid="r1", ntype=NotificationType.REFILL_REMINDER))
        self.queue.push(_make_notification(nid="r2", ntype=NotificationType.REFILL_REMINDER))
        self.queue.push(_make_notification(nid="m1", ntype=NotificationType.MARKETING))
        self.assertEqual(self.queue.total_size(), 3)

    def test_size_per_partition(self):
        self.queue.push(_make_notification(nid="r1", ntype=NotificationType.REFILL_REMINDER))
        self.queue.push(_make_notification(nid="r2", ntype=NotificationType.REFILL_REMINDER))
        self.assertEqual(self.queue.size(NotificationType.REFILL_REMINDER), 2)
        self.assertEqual(self.queue.size(NotificationType.MARKETING), 0)


if __name__ == "__main__":
    unittest.main()
