from datetime import datetime
from typing import Callable, Optional

from notification_service.models import (
    Notification,
    NotificationType,
    NotificationStatus,
    MetricEventType,
)
from notification_service.dao import NotificationDao, PatientPreferenceDao
from notification_service.queue import PartitionedQueue
from notification_service.cache import NotificationCache
from notification_service.rules import EligibilityChain, CheckContext
from notification_service.providers import SendProviderFactory
from notification_service.metrics import MetricsCollector


class ProcessingWorker:
    def __init__(self,
                 processing_queue: PartitionedQueue,
                 send_queue: PartitionedQueue,
                 notification_dao: NotificationDao,
                 notification_cache: NotificationCache,
                 eligibility_chain: EligibilityChain,
                 preference_dao: PatientPreferenceDao,
                 metrics: MetricsCollector,
                 clock: Callable[[], datetime] = datetime.now):
        self._processing_queue = processing_queue
        self._send_queue = send_queue
        self._notification_dao = notification_dao
        self._cache = notification_cache
        self._chain = eligibility_chain
        self._preference_dao = preference_dao
        self._metrics = metrics
        self._clock = clock

    def process_next(self, notification_type: NotificationType) -> Optional[Notification]:
        notification = self._processing_queue.take(notification_type)
        if notification is None:
            return None

        self._notification_dao.update_status(
            notification.notification_id, NotificationStatus.PROCESSING
        )

        self._cache.set(notification)

        preference = self._preference_dao.get_by_patient_id(notification.patient_id)

        recent = self._cache.get_recent_for_patient(
            notification.patient_id,
            notification.notification_type,
            window_seconds=3600,
        )
        recent_excluding_self = [
            n for n in recent if n.notification_id != notification.notification_id
        ]

        context = CheckContext(
            notification=notification,
            preference=preference,
            current_time=self._clock(),
            recent_notifications=recent_excluding_self,
        )

        result = self._chain.evaluate(context)

        if not result.passed:
            self._notification_dao.update_status(
                notification.notification_id, result.rejection_reason
            )
            status_to_metric = {
                NotificationStatus.OPTED_OUT: MetricEventType.OPTED_OUT,
                NotificationStatus.QUIET_HOURS: MetricEventType.QUIET_HOURS,
                NotificationStatus.THROTTLED: MetricEventType.THROTTLED,
                NotificationStatus.DEDUPED: MetricEventType.DEDUPED,
            }
            metric_type = status_to_metric.get(result.rejection_reason)
            if metric_type:
                self._metrics.record(metric_type, notification)
            return notification

        self._notification_dao.update_status(
            notification.notification_id, NotificationStatus.READY_TO_SEND
        )
        self._send_queue.push(notification)
        return notification


class SendWorker:
    def __init__(self,
                 send_queue: PartitionedQueue,
                 notification_dao: NotificationDao,
                 provider_factory: SendProviderFactory,
                 metrics: MetricsCollector):
        self._send_queue = send_queue
        self._notification_dao = notification_dao
        self._provider_factory = provider_factory
        self._metrics = metrics

    def process_next(self, notification_type: NotificationType) -> Optional[Notification]:
        notification = self._send_queue.take(notification_type)
        if notification is None:
            return None

        self._notification_dao.update_status(
            notification.notification_id, NotificationStatus.SENDING
        )

        provider = self._provider_factory.get_provider(notification.channel)
        success = provider.send(notification.patient_id, notification.payload)

        if success:
            self._notification_dao.update_status(
                notification.notification_id, NotificationStatus.SENT
            )
            self._metrics.record(MetricEventType.SENT, notification)
        else:
            self._notification_dao.update_status(
                notification.notification_id, NotificationStatus.FAILED
            )
            self._metrics.record(MetricEventType.FAILED, notification)

        return notification
