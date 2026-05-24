from datetime import time
from typing import Optional

from fastapi import FastAPI, HTTPException

from notification_service.models import (
    Channel,
    NotificationType,
    NotificationStatus,
    PatientPreference,
    QuietHoursWindow,
    Notification,
    MetricEventType,
)
from notification_service.facade import build_facade
from notification_service.schemas import (
    CreateNotificationRequest,
    NotificationResponse,
    RegisterPatientRequest,
    PatientResponse,
    SetPreferencesRequest,
    PreferenceResponse,
    ProcessResponse,
    DrainResponse,
    ReportResponse,
    NotificationListResponse,
)


app = FastAPI(title="Patient Notification Service")
facade = build_facade()


def _notification_to_response(n: Notification) -> NotificationResponse:
    return NotificationResponse(
        notification_id=n.notification_id,
        patient_id=n.patient_id,
        notification_type=n.notification_type.value,
        channel=n.channel.value,
        status=n.status.value,
        payload=n.payload,
        caller=n.caller,
        created_at=n.created_at,
        updated_at=n.updated_at,
    )


def _parse_notification_type(value: str) -> NotificationType:
    try:
        return NotificationType(value)
    except ValueError:
        valid = [t.value for t in NotificationType]
        raise HTTPException(
            status_code=422,
            detail=f"Invalid notification_type: '{value}'. Must be one of {valid}",
        )


def _parse_channel(value: str) -> Channel:
    try:
        return Channel(value)
    except ValueError:
        valid = [c.value for c in Channel]
        raise HTTPException(
            status_code=422,
            detail=f"Invalid channel: '{value}'. Must be one of {valid}",
        )


def _parse_time(value: str) -> time:
    try:
        parts = value.split(":")
        return time(int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        raise HTTPException(status_code=422, detail=f"Invalid time format: '{value}'. Use HH:MM")


@app.post("/notification/create", response_model=NotificationResponse)
def create_notification(request: CreateNotificationRequest):
    ntype = _parse_notification_type(request.notification_type)
    n = facade.accept_notification(
        request.patient_id, ntype, request.payload, request.caller
    )
    return _notification_to_response(n)


@app.post("/patient/register", response_model=PatientResponse)
def register_patient(request: RegisterPatientRequest):
    patient = facade.register_patient(request.patient_id, request.name)
    return PatientResponse(patient_id=patient.patient_id, name=patient.name)


@app.post("/patient/preferences", response_model=PreferenceResponse)
def set_preferences(request: SetPreferencesRequest):
    channel = _parse_channel(request.preferred_channel)
    opted_out = {_parse_notification_type(t) for t in request.opted_out_types}

    quiet_hours = None
    if request.quiet_hours_start and request.quiet_hours_end:
        quiet_hours = QuietHoursWindow(
            start=_parse_time(request.quiet_hours_start),
            end=_parse_time(request.quiet_hours_end),
        )

    pref = PatientPreference(
        patient_id=request.patient_id,
        allow_notifications=request.allow_notifications,
        preferred_channel=channel,
        quiet_hours=quiet_hours,
        opted_out_types=opted_out,
    )
    facade.set_patient_preferences(pref)

    return PreferenceResponse(
        patient_id=pref.patient_id,
        allow_notifications=pref.allow_notifications,
        preferred_channel=pref.preferred_channel.value,
        quiet_hours_start=request.quiet_hours_start,
        quiet_hours_end=request.quiet_hours_end,
        opted_out_types=[t.value for t in pref.opted_out_types],
    )


@app.get("/patient/{patient_id}/preferences", response_model=PreferenceResponse)
def get_preferences(patient_id: str):
    pref = facade.get_patient_preferences(patient_id)
    if pref is None:
        raise HTTPException(status_code=404, detail=f"No preferences found for patient: {patient_id}")
    return PreferenceResponse(
        patient_id=pref.patient_id,
        allow_notifications=pref.allow_notifications,
        preferred_channel=pref.preferred_channel.value,
        quiet_hours_start=pref.quiet_hours.start.strftime("%H:%M") if pref.quiet_hours else None,
        quiet_hours_end=pref.quiet_hours.end.strftime("%H:%M") if pref.quiet_hours else None,
        opted_out_types=[t.value for t in pref.opted_out_types],
    )


@app.post("/pipeline/process/{notification_type}", response_model=ProcessResponse)
def process_next(notification_type: str):
    ntype = _parse_notification_type(notification_type)
    result = facade.process_next(ntype)
    if result is None:
        return ProcessResponse(processed=False)
    return ProcessResponse(processed=True, notification=_notification_to_response(result))


@app.post("/pipeline/send/{notification_type}", response_model=ProcessResponse)
def send_next(notification_type: str):
    ntype = _parse_notification_type(notification_type)
    result = facade.send_next(ntype)
    if result is None:
        return ProcessResponse(processed=False)
    return ProcessResponse(processed=True, notification=_notification_to_response(result))


@app.post("/pipeline/drain/{notification_type}", response_model=DrainResponse)
def drain_pipeline(notification_type: str):
    ntype = _parse_notification_type(notification_type)
    results = facade.drain_pipeline(ntype)
    return DrainResponse(
        notifications=[_notification_to_response(n) for n in results]
    )


@app.get("/notifications", response_model=NotificationListResponse)
def get_notifications(patient_id: Optional[str] = None,
                      notification_type: Optional[str] = None):
    if patient_id:
        notifications = facade.get_notifications_by_patient(patient_id)
    elif notification_type:
        ntype = _parse_notification_type(notification_type)
        notifications = facade.get_notifications_by_type(ntype)
    else:
        notifications = facade.get_all_notifications()
    return NotificationListResponse(
        notifications=[_notification_to_response(n) for n in notifications]
    )


@app.get("/report/type/{notification_type}", response_model=ReportResponse)
def report_by_type(notification_type: str):
    ntype = _parse_notification_type(notification_type)
    counts = facade.get_report_by_type(ntype)
    return ReportResponse(counts={k.value: v for k, v in counts.items()})


@app.get("/report/caller/{caller}", response_model=ReportResponse)
def report_by_caller(caller: str):
    counts = facade.get_report_by_caller(caller)
    return ReportResponse(counts={k.value: v for k, v in counts.items()})


@app.get("/report/summary", response_model=ReportResponse)
def report_summary():
    counts = facade.get_summary_report()
    return ReportResponse(counts={k.value: v for k, v in counts.items()})
