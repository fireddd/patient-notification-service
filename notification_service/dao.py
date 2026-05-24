from abc import ABC, abstractmethod
from datetime import datetime
from threading import Lock
from typing import Optional

from notification_service.models import (
    Patient,
    PatientPreference,
    Notification,
    NotificationStatus,
    NotificationType,
    MetricEvent,
    MetricEventType,
)


class PatientDao(ABC):
    @abstractmethod
    def save(self, patient: Patient) -> None:
        pass

    @abstractmethod
    def get_by_id(self, patient_id: str) -> Optional[Patient]:
        pass

    @abstractmethod
    def get_all(self) -> list[Patient]:
        pass


class PatientPreferenceDao(ABC):
    @abstractmethod
    def save(self, preference: PatientPreference) -> None:
        pass

    @abstractmethod
    def get_by_patient_id(self, patient_id: str) -> Optional[PatientPreference]:
        pass


class NotificationDao(ABC):
    @abstractmethod
    def save(self, notification: Notification) -> None:
        pass

    @abstractmethod
    def get_by_id(self, notification_id: str) -> Optional[Notification]:
        pass

    @abstractmethod
    def get_by_patient_id(self, patient_id: str) -> list[Notification]:
        pass

    @abstractmethod
    def get_by_type(self, notification_type: NotificationType) -> list[Notification]:
        pass

    @abstractmethod
    def get_all(self) -> list[Notification]:
        pass

    @abstractmethod
    def update_status(self, notification_id: str, status: NotificationStatus) -> None:
        pass


class MetricEventDao(ABC):
    @abstractmethod
    def record(self, event: MetricEvent) -> None:
        pass

    @abstractmethod
    def get_all(self) -> list[MetricEvent]:
        pass

    @abstractmethod
    def get_by_type(self, notification_type: NotificationType) -> list[MetricEvent]:
        pass

    @abstractmethod
    def get_by_caller(self, caller: str) -> list[MetricEvent]:
        pass


class InMemoryPatientDao(PatientDao):
    def __init__(self):
        self._store: dict[str, Patient] = {}
        self._lock = Lock()

    def save(self, patient: Patient) -> None:
        with self._lock:
            self._store[patient.patient_id] = patient

    def get_by_id(self, patient_id: str) -> Optional[Patient]:
        with self._lock:
            return self._store.get(patient_id)

    def get_all(self) -> list[Patient]:
        with self._lock:
            return list(self._store.values())


class InMemoryPatientPreferenceDao(PatientPreferenceDao):
    def __init__(self):
        self._store: dict[str, PatientPreference] = {}
        self._lock = Lock()

    def save(self, preference: PatientPreference) -> None:
        with self._lock:
            self._store[preference.patient_id] = preference

    def get_by_patient_id(self, patient_id: str) -> Optional[PatientPreference]:
        with self._lock:
            return self._store.get(patient_id)


class InMemoryNotificationDao(NotificationDao):
    def __init__(self):
        self._store: dict[str, Notification] = {}
        self._lock = Lock()

    def save(self, notification: Notification) -> None:
        with self._lock:
            self._store[notification.notification_id] = notification

    def get_by_id(self, notification_id: str) -> Optional[Notification]:
        with self._lock:
            return self._store.get(notification_id)

    def get_by_patient_id(self, patient_id: str) -> list[Notification]:
        with self._lock:
            return [n for n in self._store.values() if n.patient_id == patient_id]

    def get_by_type(self, notification_type: NotificationType) -> list[Notification]:
        with self._lock:
            return [n for n in self._store.values() if n.notification_type == notification_type]

    def get_all(self) -> list[Notification]:
        with self._lock:
            return list(self._store.values())

    def update_status(self, notification_id: str, status: NotificationStatus) -> None:
        with self._lock:
            notification = self._store.get(notification_id)
            if notification is None:
                raise ValueError(f"Notification not found: {notification_id}")
            notification.status = status
            notification.updated_at = datetime.now()


class InMemoryMetricEventDao(MetricEventDao):
    def __init__(self):
        self._events: list[MetricEvent] = []
        self._lock = Lock()

    def record(self, event: MetricEvent) -> None:
        with self._lock:
            self._events.append(event)

    def get_all(self) -> list[MetricEvent]:
        with self._lock:
            return list(self._events)

    def get_by_type(self, notification_type: NotificationType) -> list[MetricEvent]:
        with self._lock:
            return [e for e in self._events if e.notification_type == notification_type]

    def get_by_caller(self, caller: str) -> list[MetricEvent]:
        with self._lock:
            return [e for e in self._events if e.caller == caller]
