from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class CreateNotificationRequest(BaseModel):
    patient_id: str
    notification_type: str
    payload: dict
    caller: str = ""


class NotificationResponse(BaseModel):
    notification_id: str
    patient_id: str
    notification_type: str
    channel: str
    status: str
    payload: dict
    caller: str
    created_at: datetime
    updated_at: datetime


class RegisterPatientRequest(BaseModel):
    patient_id: str
    name: str


class PatientResponse(BaseModel):
    patient_id: str
    name: str


class SetPreferencesRequest(BaseModel):
    patient_id: str
    allow_notifications: bool = True
    preferred_channel: str = "sms"
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    opted_out_types: list[str] = []


class PreferenceResponse(BaseModel):
    patient_id: str
    allow_notifications: bool
    preferred_channel: str
    quiet_hours_start: Optional[str]
    quiet_hours_end: Optional[str]
    opted_out_types: list[str]


class ProcessResponse(BaseModel):
    processed: bool
    notification: Optional[NotificationResponse] = None


class DrainResponse(BaseModel):
    notifications: list[NotificationResponse]


class ReportResponse(BaseModel):
    counts: dict[str, int]


class NotificationListResponse(BaseModel):
    notifications: list[NotificationResponse]
