from datetime import datetime
from typing import Callable, Optional

from notification_service.models import (
    Patient,
    PatientPreference,
    Notification,
    NotificationType,
    MetricEventType,
)
from notification_service.dao import (
    InMemoryPatientDao,
    InMemoryPatientPreferenceDao,
    InMemoryNotificationDao,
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
from notification_service.providers import SendProviderFactory
from notification_service.metrics import MetricsCollector
from notification_service.service import PatientService, NotificationService, QueryService
from notification_service.workers import ProcessingWorker, SendWorker


class NotificationFacade:
    def __init__(self,
                 notification_service: NotificationService,
                 patient_service: PatientService,
                 query_service: QueryService,
                 processing_worker: ProcessingWorker,
                 send_worker: SendWorker):
        self._notification_service = notification_service
        self._patient_service = patient_service
        self._query_service = query_service
        self._processing_worker = processing_worker
        self._send_worker = send_worker

    def register_patient(self, patient_id: str, name: str) -> Patient:
        return self._patient_service.register_patient(patient_id, name)

    def set_patient_preferences(self, preference: PatientPreference) -> None:
        self._patient_service.set_preferences(preference)

    def get_patient_preferences(self, patient_id: str) -> Optional[PatientPreference]:
        return self._patient_service.get_preferences(patient_id)

    def accept_notification(self, patient_id: str,
                            notification_type: NotificationType,
                            payload: dict,
                            caller: str = "") -> Notification:
        return self._notification_service.accept_notification(
            patient_id, notification_type, payload, caller
        )

    def process_next(self, notification_type: NotificationType) -> Optional[Notification]:
        return self._processing_worker.process_next(notification_type)

    def send_next(self, notification_type: NotificationType) -> Optional[Notification]:
        return self._send_worker.process_next(notification_type)

    def drain_pipeline(self, notification_type: NotificationType) -> list[Notification]:
        results = []
        while True:
            processed = self.process_next(notification_type)
            if processed is None:
                break
            results.append(processed)
        while True:
            sent = self.send_next(notification_type)
            if sent is None:
                break
            results.append(sent)
        return results

    def get_notifications_by_patient(self, patient_id: str) -> list[Notification]:
        return self._query_service.get_notifications_by_patient(patient_id)

    def get_notifications_by_type(self, notification_type: NotificationType) -> list[Notification]:
        return self._query_service.get_notifications_by_type(notification_type)

    def get_all_notifications(self) -> list[Notification]:
        return self._query_service.get_all_notifications()

    def get_report_by_type(self, notification_type: NotificationType) -> dict[MetricEventType, int]:
        return self._query_service.get_report_by_type(notification_type)

    def get_report_by_caller(self, caller: str) -> dict[MetricEventType, int]:
        return self._query_service.get_report_by_caller(caller)

    def get_summary_report(self) -> dict[MetricEventType, int]:
        return self._query_service.get_summary_report()


def build_facade(
    throttle_max: int = 3,
    throttle_window: int = 3600,
    dedup_window: int = 300,
    cache_ttl: int = 3600,
    clock: Callable[[], datetime] = datetime.now,
) -> NotificationFacade:
    patient_dao = InMemoryPatientDao()
    preference_dao = InMemoryPatientPreferenceDao()
    notification_dao = InMemoryNotificationDao()
    metric_event_dao = InMemoryMetricEventDao()

    processing_queue = PartitionedQueue()
    send_queue = PartitionedQueue()
    cache = NotificationCache(default_ttl_seconds=cache_ttl)

    eligibility_chain = EligibilityChain([
        PreferenceRule(),
        QuietHoursRule(),
        ThrottleRule(max_per_window=throttle_max, window_seconds=throttle_window),
        DedupRule(window_seconds=dedup_window),
    ])
    provider_factory = SendProviderFactory()

    metrics = MetricsCollector(metric_event_dao)

    patient_service = PatientService(patient_dao, preference_dao)
    notification_service = NotificationService(
        notification_dao, preference_dao, processing_queue, metrics
    )
    query_service = QueryService(notification_dao, metrics)

    processing_worker = ProcessingWorker(
        processing_queue, send_queue, notification_dao, cache,
        eligibility_chain, preference_dao, metrics, clock,
    )
    send_worker = SendWorker(send_queue, notification_dao, provider_factory, metrics)

    return NotificationFacade(
        notification_service, patient_service, query_service,
        processing_worker, send_worker,
    )
