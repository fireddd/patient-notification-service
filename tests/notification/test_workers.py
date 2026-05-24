import unittest
from datetime import datetime, time, timedelta

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
    PatientPreference,
    QuietHoursWindow,
    MetricEventType,
)
from notification_service.dao import (
    InMemoryNotificationDao,
    InMemoryPatientPreferenceDao,
    InMemoryMetricEventDao,
)
from notification_service.queue import PartitionedQueue
from notification_service.cache import NotificationCache
from notification_service.rules import (
    EligibilityChain,
    PreferenceRule,
    QuietHoursRule,
    ThrottleRule,
    DedupRule,
)
from notification_service.providers import SendProviderFactory, SendProvider
from notification_service.metrics import MetricsCollector
from notification_service.workers import ProcessingWorker, SendWorker


def _make_notification(nid="n1", pid="p1",
                       ntype=NotificationType.REFILL_REMINDER,
                       channel=Channel.SMS, payload=None, caller="pharmacy",
                       created_at=None):
    n = Notification(
        notification_id=nid,
        patient_id=pid,
        notification_type=ntype,
        channel=channel,
        payload=payload or {"msg": "test"},
        caller=caller,
    )
    if created_at is not None:
        n.created_at = created_at
    return n


def _build_processing_worker(notification_dao=None, preference_dao=None,
                              processing_queue=None, send_queue=None,
                              cache=None, chain=None, metrics=None,
                              clock=None):
    notification_dao = notification_dao or InMemoryNotificationDao()
    preference_dao = preference_dao or InMemoryPatientPreferenceDao()
    processing_queue = processing_queue or PartitionedQueue()
    send_queue = send_queue or PartitionedQueue()
    cache = cache or NotificationCache(default_ttl_seconds=3600)
    metric_dao = InMemoryMetricEventDao()
    metrics = metrics or MetricsCollector(metric_dao)
    chain = chain or EligibilityChain([
        PreferenceRule(),
        QuietHoursRule(),
        ThrottleRule(max_per_window=3, window_seconds=3600),
        DedupRule(window_seconds=300),
    ])
    clock = clock or datetime.now

    worker = ProcessingWorker(
        processing_queue, send_queue, notification_dao, cache,
        chain, preference_dao, metrics, clock,
    )
    return worker, notification_dao, preference_dao, processing_queue, send_queue, cache, metrics, metric_dao


class TestProcessingWorker(unittest.TestCase):
    def test_empty_queue_returns_none(self):
        worker, *_ = _build_processing_worker()
        result = worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertIsNone(result)

    def test_passes_all_checks(self):
        notification_dao = InMemoryNotificationDao()
        processing_queue = PartitionedQueue()
        send_queue = PartitionedQueue()

        n = _make_notification()
        notification_dao.save(n)
        processing_queue.push(n)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            processing_queue=processing_queue,
            send_queue=send_queue,
        )

        result = worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertIsNotNone(result)
        stored = notification_dao.get_by_id("n1")
        self.assertEqual(stored.status, NotificationStatus.READY_TO_SEND)
        self.assertEqual(send_queue.size(NotificationType.REFILL_REMINDER), 1)

    def test_rejects_opted_out_patient(self):
        notification_dao = InMemoryNotificationDao()
        preference_dao = InMemoryPatientPreferenceDao()
        processing_queue = PartitionedQueue()
        send_queue = PartitionedQueue()

        preference_dao.save(PatientPreference(
            patient_id="p1",
            opted_out_types={NotificationType.MARKETING},
        ))

        n = _make_notification(ntype=NotificationType.MARKETING)
        notification_dao.save(n)
        processing_queue.push(n)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            preference_dao=preference_dao,
            processing_queue=processing_queue,
            send_queue=send_queue,
        )

        result = worker.process_next(NotificationType.MARKETING)
        self.assertIsNotNone(result)
        stored = notification_dao.get_by_id("n1")
        self.assertEqual(stored.status, NotificationStatus.OPTED_OUT)
        self.assertEqual(send_queue.size(NotificationType.MARKETING), 0)

    def test_rejects_during_quiet_hours(self):
        notification_dao = InMemoryNotificationDao()
        preference_dao = InMemoryPatientPreferenceDao()
        processing_queue = PartitionedQueue()
        send_queue = PartitionedQueue()

        preference_dao.save(PatientPreference(
            patient_id="p1",
            quiet_hours=QuietHoursWindow(start=time(22, 0), end=time(7, 0)),
        ))

        n = _make_notification()
        notification_dao.save(n)
        processing_queue.push(n)

        clock = lambda: datetime(2026, 1, 1, 23, 0)
        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            preference_dao=preference_dao,
            processing_queue=processing_queue,
            send_queue=send_queue,
            clock=clock,
        )

        result = worker.process_next(NotificationType.REFILL_REMINDER)
        stored = notification_dao.get_by_id("n1")
        self.assertEqual(stored.status, NotificationStatus.QUIET_HOURS)
        self.assertEqual(send_queue.size(NotificationType.REFILL_REMINDER), 0)

    def test_rejects_throttled(self):
        notification_dao = InMemoryNotificationDao()
        processing_queue = PartitionedQueue()
        send_queue = PartitionedQueue()
        cache = NotificationCache(default_ttl_seconds=3600)

        now = datetime.now()
        for i in range(3):
            existing = _make_notification(
                nid=f"existing_{i}",
                created_at=now - timedelta(minutes=10 * (i + 1)),
            )
            notification_dao.save(existing)
            cache.set(existing)

        new_n = _make_notification(nid="new1")
        notification_dao.save(new_n)
        processing_queue.push(new_n)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            processing_queue=processing_queue,
            send_queue=send_queue,
            cache=cache,
        )

        result = worker.process_next(NotificationType.REFILL_REMINDER)
        stored = notification_dao.get_by_id("new1")
        self.assertEqual(stored.status, NotificationStatus.THROTTLED)
        self.assertEqual(send_queue.size(NotificationType.REFILL_REMINDER), 0)

    def test_rejects_duplicate(self):
        notification_dao = InMemoryNotificationDao()
        processing_queue = PartitionedQueue()
        send_queue = PartitionedQueue()
        cache = NotificationCache(default_ttl_seconds=3600)

        payload = {"msg": "Your refill is ready"}
        existing = _make_notification(nid="existing1", payload=payload)
        notification_dao.save(existing)
        cache.set(existing)

        duplicate = _make_notification(nid="dup1", payload=payload)
        notification_dao.save(duplicate)
        processing_queue.push(duplicate)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            processing_queue=processing_queue,
            send_queue=send_queue,
            cache=cache,
        )

        result = worker.process_next(NotificationType.REFILL_REMINDER)
        stored = notification_dao.get_by_id("dup1")
        self.assertEqual(stored.status, NotificationStatus.DEDUPED)

    def test_stores_in_cache(self):
        notification_dao = InMemoryNotificationDao()
        processing_queue = PartitionedQueue()
        cache = NotificationCache(default_ttl_seconds=3600)

        n = _make_notification()
        notification_dao.save(n)
        processing_queue.push(n)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            processing_queue=processing_queue,
            cache=cache,
        )

        worker.process_next(NotificationType.REFILL_REMINDER)
        cached = cache.get("n1")
        self.assertIsNotNone(cached)

    def test_records_metric_on_rejection(self):
        notification_dao = InMemoryNotificationDao()
        preference_dao = InMemoryPatientPreferenceDao()
        processing_queue = PartitionedQueue()
        metric_dao = InMemoryMetricEventDao()
        metrics = MetricsCollector(metric_dao)

        preference_dao.save(PatientPreference(
            patient_id="p1", allow_notifications=False,
        ))

        n = _make_notification()
        notification_dao.save(n)
        processing_queue.push(n)

        worker, *_ = _build_processing_worker(
            notification_dao=notification_dao,
            preference_dao=preference_dao,
            processing_queue=processing_queue,
            metrics=metrics,
        )

        worker.process_next(NotificationType.REFILL_REMINDER)
        events = metric_dao.get_all()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, MetricEventType.OPTED_OUT)


class TestSendWorker(unittest.TestCase):
    def _build_send_worker(self, provider_factory=None):
        send_queue = PartitionedQueue()
        notification_dao = InMemoryNotificationDao()
        metric_dao = InMemoryMetricEventDao()
        metrics = MetricsCollector(metric_dao)
        provider_factory = provider_factory or SendProviderFactory()

        worker = SendWorker(send_queue, notification_dao, provider_factory, metrics)
        return worker, send_queue, notification_dao, metrics, metric_dao

    def test_empty_queue_returns_none(self):
        worker, *_ = self._build_send_worker()
        result = worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertIsNone(result)

    def test_sends_via_correct_provider(self):
        worker, send_queue, notification_dao, _, _ = self._build_send_worker()
        n = _make_notification(channel=Channel.SMS)
        notification_dao.save(n)
        send_queue.push(n)

        result = worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertIsNotNone(result)
        stored = notification_dao.get_by_id("n1")
        self.assertEqual(stored.status, NotificationStatus.SENT)

    def test_updates_status_to_sent(self):
        worker, send_queue, notification_dao, _, _ = self._build_send_worker()
        n = _make_notification()
        notification_dao.save(n)
        send_queue.push(n)

        worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertEqual(notification_dao.get_by_id("n1").status, NotificationStatus.SENT)

    def test_records_sent_metric(self):
        worker, send_queue, notification_dao, _, metric_dao = self._build_send_worker()
        n = _make_notification()
        notification_dao.save(n)
        send_queue.push(n)

        worker.process_next(NotificationType.REFILL_REMINDER)
        events = metric_dao.get_all()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].event_type, MetricEventType.SENT)

    def test_handles_provider_failure(self):
        class FailingProvider(SendProvider):
            def send(self, patient_id: str, payload: dict) -> bool:
                return False

        factory = SendProviderFactory()
        factory.register(Channel.SMS, FailingProvider())

        worker, send_queue, notification_dao, _, metric_dao = self._build_send_worker(
            provider_factory=factory
        )
        n = _make_notification()
        notification_dao.save(n)
        send_queue.push(n)

        worker.process_next(NotificationType.REFILL_REMINDER)
        stored = notification_dao.get_by_id("n1")
        self.assertEqual(stored.status, NotificationStatus.FAILED)
        events = metric_dao.get_all()
        self.assertEqual(events[0].event_type, MetricEventType.FAILED)

    def test_routes_email_to_email_provider(self):
        worker, send_queue, notification_dao, _, _ = self._build_send_worker()
        n = _make_notification(channel=Channel.EMAIL)
        notification_dao.save(n)
        send_queue.push(n)

        worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertEqual(notification_dao.get_by_id("n1").status, NotificationStatus.SENT)

    def test_routes_push_to_push_provider(self):
        worker, send_queue, notification_dao, _, _ = self._build_send_worker()
        n = _make_notification(channel=Channel.PUSH)
        notification_dao.save(n)
        send_queue.push(n)

        worker.process_next(NotificationType.REFILL_REMINDER)
        self.assertEqual(notification_dao.get_by_id("n1").status, NotificationStatus.SENT)


if __name__ == "__main__":
    unittest.main()
