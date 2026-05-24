from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from notification_service.models import (
    Notification,
    PatientPreference,
    NotificationStatus,
)


@dataclass
class CheckContext:
    notification: Notification
    preference: Optional[PatientPreference]
    current_time: datetime
    recent_notifications: list[Notification]


@dataclass
class CheckResult:
    passed: bool
    rejection_reason: Optional[NotificationStatus] = None


class EligibilityRule(ABC):
    @abstractmethod
    def check(self, context: CheckContext) -> CheckResult:
        pass


class PreferenceRule(EligibilityRule):
    def check(self, context: CheckContext) -> CheckResult:
        if context.preference is None:
            return CheckResult(passed=True)
        if not context.preference.allow_notifications:
            return CheckResult(passed=False, rejection_reason=NotificationStatus.OPTED_OUT)
        if context.notification.notification_type in context.preference.opted_out_types:
            return CheckResult(passed=False, rejection_reason=NotificationStatus.OPTED_OUT)
        return CheckResult(passed=True)


class QuietHoursRule(EligibilityRule):
    def check(self, context: CheckContext) -> CheckResult:
        if context.preference is None or context.preference.quiet_hours is None:
            return CheckResult(passed=True)

        window = context.preference.quiet_hours
        current = context.current_time.time()
        start = window.start
        end = window.end

        if start <= end:
            in_quiet = start <= current < end
        else:
            in_quiet = current >= start or current < end

        if in_quiet:
            return CheckResult(passed=False, rejection_reason=NotificationStatus.QUIET_HOURS)
        return CheckResult(passed=True)


class ThrottleRule(EligibilityRule):
    def __init__(self, max_per_window: int = 3, window_seconds: int = 3600):
        self._max_per_window = max_per_window
        self._window_seconds = window_seconds

    def check(self, context: CheckContext) -> CheckResult:
        cutoff = context.current_time.timestamp() - self._window_seconds
        count = sum(
            1 for n in context.recent_notifications
            if n.patient_id == context.notification.patient_id
            and n.notification_type == context.notification.notification_type
            and n.created_at.timestamp() >= cutoff
        )
        if count >= self._max_per_window:
            return CheckResult(passed=False, rejection_reason=NotificationStatus.THROTTLED)
        return CheckResult(passed=True)


class DedupRule(EligibilityRule):
    def __init__(self, window_seconds: int = 300):
        self._window_seconds = window_seconds

    def check(self, context: CheckContext) -> CheckResult:
        cutoff = context.current_time.timestamp() - self._window_seconds
        for n in context.recent_notifications:
            if (n.patient_id == context.notification.patient_id
                    and n.notification_type == context.notification.notification_type
                    and n.payload == context.notification.payload
                    and n.created_at.timestamp() >= cutoff):
                return CheckResult(passed=False, rejection_reason=NotificationStatus.DEDUPED)
        return CheckResult(passed=True)


class EligibilityChain:
    def __init__(self, rules: list[EligibilityRule]):
        self._rules = rules

    def evaluate(self, context: CheckContext) -> CheckResult:
        for rule in self._rules:
            result = rule.check(context)
            if not result.passed:
                return result
        return CheckResult(passed=True)
