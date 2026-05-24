from threading import Lock
from typing import Optional

from notification_service.models import Notification, NotificationType


class InMemoryQueue:
    def __init__(self):
        self._items: list[Notification] = []
        self._lock = Lock()

    def push(self, notification: Notification) -> None:
        with self._lock:
            self._items.append(notification)

    def take(self) -> Optional[Notification]:
        with self._lock:
            if not self._items:
                return None
            return self._items.pop(0)

    def peek(self) -> Optional[Notification]:
        with self._lock:
            if not self._items:
                return None
            return self._items[0]

    def size(self) -> int:
        with self._lock:
            return len(self._items)

    def is_empty(self) -> bool:
        with self._lock:
            return len(self._items) == 0


class PartitionedQueue:
    def __init__(self):
        self._queues: dict[NotificationType, InMemoryQueue] = {}
        self._lock = Lock()

    def _get_or_create(self, notification_type: NotificationType) -> InMemoryQueue:
        with self._lock:
            if notification_type not in self._queues:
                self._queues[notification_type] = InMemoryQueue()
            return self._queues[notification_type]

    def push(self, notification: Notification) -> None:
        queue = self._get_or_create(notification.notification_type)
        queue.push(notification)

    def take(self, notification_type: NotificationType) -> Optional[Notification]:
        queue = self._get_or_create(notification_type)
        return queue.take()

    def size(self, notification_type: NotificationType) -> int:
        queue = self._get_or_create(notification_type)
        return queue.size()

    def total_size(self) -> int:
        with self._lock:
            return sum(q.size() for q in self._queues.values())
