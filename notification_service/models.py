import enum
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Optional


class Channel(enum.Enum):
    SMS = "sms"
    EMAIL = "email"
    PUSH = "push"


class NotificationType(enum.Enum):
    REFILL_REMINDER = "refill_reminder"
    DELAY_ALERT = "delay_alert"
    PRIOR_AUTH_UPDATE = "prior_auth_update"
    ORDER_READY = "order_ready"
    MARKETING = "marketing"


class NotificationStatus(enum.Enum):
    ACCEPTED = "accepted"
    PROCESSING = "processing"
    OPTED_OUT = "opted_out"
    QUIET_HOURS = "quiet_hours"
    THROTTLED = "throttled"
    DEDUPED = "deduped"
    READY_TO_SEND = "ready_to_send"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class MetricEventType(enum.Enum):
    ACCEPTED = "accepted"
    SENT = "sent"
    OPTED_OUT = "opted_out"
    QUIET_HOURS = "quiet_hours"
    THROTTLED = "throttled"
    DEDUPED = "deduped"
    FAILED = "failed"


@dataclass
class Patient:
    patient_id: str
    name: str


@dataclass
class QuietHoursWindow:
    start: time
    end: time


@dataclass
class PatientPreference:
    patient_id: str
    allow_notifications: bool = True
    preferred_channel: Channel = Channel.SMS
    quiet_hours: Optional[QuietHoursWindow] = None
    opted_out_types: set[NotificationType] = field(default_factory=set)


@dataclass
class Notification:
    notification_id: str
    patient_id: str
    notification_type: NotificationType
    channel: Channel
    payload: dict
    status: NotificationStatus = NotificationStatus.ACCEPTED
    caller: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class MetricEvent:
    event_type: MetricEventType
    notification_type: NotificationType
    caller: str
    patient_id: str
    timestamp: datetime = field(default_factory=datetime.now)
