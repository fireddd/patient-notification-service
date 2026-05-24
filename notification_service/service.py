import uuid
from typing import Optional

from notification_service.models import (
    Patient,
    PatientPreference,
    Notification,
    NotificationType,
    NotificationStatus,
    Channel,
    MetricEventType,
)
from notification_service.dao import (
    PatientDao,
    PatientPreferenceDao,
    NotificationDao,
)
from notification_service.queue import PartitionedQueue
from notification_service.metrics import MetricsCollector


class PatientService:
    def __init__(self, patient_dao: PatientDao, preference_dao: PatientPreferenceDao):
        self._patient_dao = patient_dao
        self._preference_dao = preference_dao

    def register_patient(self, patient_id: str, name: str) -> Patient:
        patient = Patient(patient_id=patient_id, name=name)
        self._patient_dao.save(patient)
        return patient

    def get_patient(self, patient_id: str) -> Patient:
        patient = self._patient_dao.get_by_id(patient_id)
        if patient is None:
            raise ValueError(f"Patient not found: {patient_id}")
        return patient

    def set_preferences(self, preference: PatientPreference) -> None:
        self._preference_dao.save(preference)

    def get_preferences(self, patient_id: str) -> Optional[PatientPreference]:
        return self._preference_dao.get_by_patient_id(patient_id)


class NotificationService:
    def __init__(self, notification_dao: NotificationDao,
                 preference_dao: PatientPreferenceDao,
                 processing_queue: PartitionedQueue,
                 metrics: MetricsCollector):
        self._notification_dao = notification_dao
        self._preference_dao = preference_dao
        self._processing_queue = processing_queue
        self._metrics = metrics

    def accept_notification(self, patient_id: str,
                            notification_type: NotificationType,
                            payload: dict,
                            caller: str = "") -> Notification:
        preference = self._preference_dao.get_by_patient_id(patient_id)
        channel = preference.preferred_channel if preference else Channel.SMS

        notification = Notification(
            notification_id=str(uuid.uuid4()),
            patient_id=patient_id,
            notification_type=notification_type,
            channel=channel,
            payload=payload,
            status=NotificationStatus.ACCEPTED,
            caller=caller,
        )

        self._notification_dao.save(notification)
        self._metrics.record(MetricEventType.ACCEPTED, notification)
        self._processing_queue.push(notification)
        return notification


class QueryService:
    def __init__(self, notification_dao: NotificationDao, metrics: MetricsCollector):
        self._notification_dao = notification_dao
        self._metrics = metrics

    def get_notifications_by_patient(self, patient_id: str) -> list[Notification]:
        return self._notification_dao.get_by_patient_id(patient_id)

    def get_notifications_by_type(self, notification_type: NotificationType) -> list[Notification]:
        return self._notification_dao.get_by_type(notification_type)

    def get_all_notifications(self) -> list[Notification]:
        return self._notification_dao.get_all()

    def get_report_by_type(self, notification_type: NotificationType) -> dict[MetricEventType, int]:
        return self._metrics.get_counts_by_type(notification_type)

    def get_report_by_caller(self, caller: str) -> dict[MetricEventType, int]:
        return self._metrics.get_counts_by_caller(caller)

    def get_summary_report(self) -> dict[MetricEventType, int]:
        return self._metrics.get_all_counts()
