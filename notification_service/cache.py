from datetime import datetime, timedelta
from threading import Lock
from typing import Optional

from notification_service.models import Notification, NotificationType


class NotificationCache:
    def __init__(self, default_ttl_seconds: int = 3600):
        self._store: dict[str, tuple[Notification, datetime]] = {}
        self._lock = Lock()
        self._default_ttl = default_ttl_seconds

    def set(self, notification: Notification) -> None:
        expires_at = datetime.now() + timedelta(seconds=self._default_ttl)
        with self._lock:
            self._store[notification.notification_id] = (notification, expires_at)

    def get(self, notification_id: str) -> Optional[Notification]:
        with self._lock:
            entry = self._store.get(notification_id)
            if entry is None:
                return None
            notification, expires_at = entry
            if datetime.now() > expires_at:
                del self._store[notification_id]
                return None
            return notification

    def get_recent_for_patient(self, patient_id: str,
                               notification_type: NotificationType,
                               window_seconds: int) -> list[Notification]:
        cutoff = datetime.now() - timedelta(seconds=window_seconds)
        with self._lock:
            result = []
            expired_keys = []
            for key, (notification, expires_at) in self._store.items():
                if datetime.now() > expires_at:
                    expired_keys.append(key)
                    continue
                if (notification.patient_id == patient_id
                        and notification.notification_type == notification_type
                        and notification.created_at >= cutoff):
                    result.append(notification)
            for key in expired_keys:
                del self._store[key]
            return result

    def delete(self, notification_id: str) -> bool:
        with self._lock:
            if notification_id in self._store:
                del self._store[notification_id]
                return True
            return False

    def size(self) -> int:
        with self._lock:
            return len(self._store)
