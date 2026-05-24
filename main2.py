from datetime import time

from notification_service.models import (
    NotificationType,
    NotificationStatus,
    Channel,
    PatientPreference,
    QuietHoursWindow,
    MetricEventType,
)
from notification_service.facade import build_facade


def status_label(status: NotificationStatus) -> str:
    return status.value.upper().replace("_", " ")


def run_demo():
    rows: list[dict] = []

    # ── Case 1: Happy path – SMS send ──────────────────────────────
    facade = build_facade()
    facade.register_patient("p1", "Alice")

    n = facade.accept_notification("p1", NotificationType.REFILL_REMINDER,
                                   {"msg": "Your refill is ready"}, caller="pharmacy")
    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    final = facade.get_notifications_by_patient("p1")[0]
    rows.append({
        "Case": "1. Happy path (SMS)",
        "Patient": "Alice (p1)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 2: Email channel preference ───────────────────────────
    facade = build_facade()
    facade.register_patient("p2", "Bob")
    facade.set_patient_preferences(PatientPreference(
        patient_id="p2", preferred_channel=Channel.EMAIL,
    ))

    n = facade.accept_notification("p2", NotificationType.ORDER_READY,
                                   {"msg": "Order is ready for pickup"}, caller="orders")
    facade.drain_pipeline(NotificationType.ORDER_READY)
    final = facade.get_notifications_by_patient("p2")[0]
    rows.append({
        "Case": "2. Email channel pref",
        "Patient": "Bob (p2)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 3: Push channel preference ────────────────────────────
    facade = build_facade()
    facade.register_patient("p3", "Carol")
    facade.set_patient_preferences(PatientPreference(
        patient_id="p3", preferred_channel=Channel.PUSH,
    ))

    n = facade.accept_notification("p3", NotificationType.DELAY_ALERT,
                                   {"msg": "Rx delayed 2 days"}, caller="pharmacy")
    facade.drain_pipeline(NotificationType.DELAY_ALERT)
    final = facade.get_notifications_by_patient("p3")[0]
    rows.append({
        "Case": "3. Push channel pref",
        "Patient": "Carol (p3)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 4: Opt-out blocks marketing ───────────────────────────
    facade = build_facade()
    facade.register_patient("p4", "Dave")
    facade.set_patient_preferences(PatientPreference(
        patient_id="p4",
        opted_out_types={NotificationType.MARKETING},
    ))

    n = facade.accept_notification("p4", NotificationType.MARKETING,
                                   {"promo": "50% off vitamins"}, caller="marketing")
    facade.drain_pipeline(NotificationType.MARKETING)
    final = facade.get_notifications_by_patient("p4")[0]
    rows.append({
        "Case": "4. Opt-out (marketing)",
        "Patient": "Dave (p4)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 5: Global notifications disabled ──────────────────────
    facade = build_facade()
    facade.register_patient("p5", "Eve")
    facade.set_patient_preferences(PatientPreference(
        patient_id="p5", allow_notifications=False,
    ))

    n = facade.accept_notification("p5", NotificationType.REFILL_REMINDER,
                                   {"msg": "Refill ready"}, caller="pharmacy")
    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    final = facade.get_notifications_by_patient("p5")[0]
    rows.append({
        "Case": "5. Global opt-out",
        "Patient": "Eve (p5)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 6: Quiet hours block ─────────────────────────────────
    from datetime import datetime
    clock_11pm = lambda: datetime(2026, 5, 22, 23, 0)
    facade = build_facade(clock=clock_11pm)
    facade.register_patient("p6", "Frank")
    facade.set_patient_preferences(PatientPreference(
        patient_id="p6",
        quiet_hours=QuietHoursWindow(start=time(22, 0), end=time(7, 0)),
    ))

    n = facade.accept_notification("p6", NotificationType.PRIOR_AUTH_UPDATE,
                                   {"msg": "Prior auth approved"}, caller="auth_team")
    facade.drain_pipeline(NotificationType.PRIOR_AUTH_UPDATE)
    final = facade.get_notifications_by_patient("p6")[0]
    rows.append({
        "Case": "6. Quiet hours (23:00)",
        "Patient": "Frank (p6)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 7: Throttle – 4th notification blocked ───────────────
    facade = build_facade(throttle_max=3)
    facade.register_patient("p7", "Grace")

    for i in range(4):
        facade.accept_notification("p7", NotificationType.REFILL_REMINDER,
                                   {"msg": f"Refill reminder #{i+1}"}, caller="pharmacy")

    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    notifications = facade.get_notifications_by_patient("p7")
    for i, notif in enumerate(notifications):
        rows.append({
            "Case": f"7. Throttle (notif #{i+1}/4)",
            "Patient": "Grace (p7)",
            "Type": notif.notification_type.value,
            "Channel": notif.channel.value,
            "Caller": notif.caller,
            "Outcome": status_label(notif.status),
        })

    # ── Case 8: Dedup – identical payload blocked ─────────────────
    facade = build_facade(dedup_window=300)
    facade.register_patient("p8", "Hank")

    payload = {"msg": "Your prescription is delayed"}
    facade.accept_notification("p8", NotificationType.DELAY_ALERT, payload, caller="pharmacy")
    facade.accept_notification("p8", NotificationType.DELAY_ALERT, payload, caller="pharmacy")

    facade.drain_pipeline(NotificationType.DELAY_ALERT)
    notifications = facade.get_notifications_by_patient("p8")
    for i, notif in enumerate(notifications):
        rows.append({
            "Case": f"8. Dedup (send #{i+1}/2)",
            "Patient": "Hank (p8)",
            "Type": notif.notification_type.value,
            "Channel": notif.channel.value,
            "Caller": notif.caller,
            "Outcome": status_label(notif.status),
        })

    # ── Case 9: Dedup allows different payload ────────────────────
    facade = build_facade(dedup_window=300)
    facade.register_patient("p9", "Iris")

    facade.accept_notification("p9", NotificationType.DELAY_ALERT,
                               {"msg": "Delayed 1 day"}, caller="pharmacy")
    facade.accept_notification("p9", NotificationType.DELAY_ALERT,
                               {"msg": "Delayed 3 days"}, caller="pharmacy")

    facade.drain_pipeline(NotificationType.DELAY_ALERT)
    notifications = facade.get_notifications_by_patient("p9")
    for i, notif in enumerate(notifications):
        rows.append({
            "Case": f"9. Different payload (#{i+1}/2)",
            "Patient": "Iris (p9)",
            "Type": notif.notification_type.value,
            "Channel": notif.channel.value,
            "Caller": notif.caller,
            "Outcome": status_label(notif.status),
        })

    # ── Case 10: Multiple callers, independent types ──────────────
    facade = build_facade()
    facade.register_patient("p10", "Jack")

    facade.accept_notification("p10", NotificationType.REFILL_REMINDER,
                               {"msg": "Refill"}, caller="pharmacy")
    facade.accept_notification("p10", NotificationType.MARKETING,
                               {"promo": "New product"}, caller="marketing")

    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    facade.drain_pipeline(NotificationType.MARKETING)
    notifications = facade.get_notifications_by_patient("p10")
    for notif in notifications:
        rows.append({
            "Case": "10. Multi-type/caller",
            "Patient": "Jack (p10)",
            "Type": notif.notification_type.value,
            "Channel": notif.channel.value,
            "Caller": notif.caller,
            "Outcome": status_label(notif.status),
        })

    # ── Case 11: Unregistered patient defaults ────────────────────
    facade = build_facade()
    n = facade.accept_notification("unknown_patient", NotificationType.ORDER_READY,
                                   {"msg": "Order ready"}, caller="orders")
    facade.drain_pipeline(NotificationType.ORDER_READY)
    final = facade.get_notifications_by_patient("unknown_patient")[0]
    rows.append({
        "Case": "11. Unregistered patient",
        "Patient": "? (unknown)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 12: Provider failure ─────────────────────────────────
    from notification_service.providers import SendProvider, SendProviderFactory
    from notification_service.facade import (
        NotificationFacade, InMemoryPatientDao, InMemoryPatientPreferenceDao,
        InMemoryNotificationDao, InMemoryMetricEventDao, PartitionedQueue,
        NotificationCache, EligibilityChain, PreferenceRule, QuietHoursRule,
        ThrottleRule, DedupRule, MetricsCollector, PatientService,
        NotificationService as NotifSvc, QueryService,
    )
    from notification_service.workers import ProcessingWorker, SendWorker

    class FailingSmsProvider(SendProvider):
        def send(self, patient_id: str, payload: dict) -> bool:
            return False

    patient_dao = InMemoryPatientDao()
    preference_dao = InMemoryPatientPreferenceDao()
    notification_dao = InMemoryNotificationDao()
    metric_event_dao = InMemoryMetricEventDao()
    processing_queue = PartitionedQueue()
    send_queue = PartitionedQueue()
    cache = NotificationCache()
    metrics = MetricsCollector(metric_event_dao)
    chain = EligibilityChain([PreferenceRule(), QuietHoursRule(), ThrottleRule(), DedupRule()])
    factory = SendProviderFactory()
    factory.register(Channel.SMS, FailingSmsProvider())

    patient_svc = PatientService(patient_dao, preference_dao)
    notif_svc = NotifSvc(notification_dao, preference_dao, processing_queue, metrics)
    query_svc = QueryService(notification_dao, metrics)
    proc_worker = ProcessingWorker(processing_queue, send_queue, notification_dao, cache,
                                   chain, preference_dao, metrics)
    send_worker = SendWorker(send_queue, notification_dao, factory, metrics)
    facade = NotificationFacade(notif_svc, patient_svc, query_svc, proc_worker, send_worker)

    patient_dao.save(from_models_Patient("p12", "Leo"))
    n = facade.accept_notification("p12", NotificationType.REFILL_REMINDER,
                                   {"msg": "Refill ready"}, caller="pharmacy")
    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    final = facade.get_notifications_by_patient("p12")[0]
    rows.append({
        "Case": "12. Provider failure",
        "Patient": "Leo (p12)",
        "Type": n.notification_type.value,
        "Channel": n.channel.value,
        "Caller": n.caller,
        "Outcome": status_label(final.status),
    })

    # ── Case 13: Report aggregation ───────────────────────────────
    facade = build_facade(throttle_max=3, dedup_window=300)
    facade.register_patient("r1", "ReportPatient")
    facade.set_patient_preferences(PatientPreference(
        patient_id="r1",
        opted_out_types={NotificationType.MARKETING},
    ))

    facade.accept_notification("r1", NotificationType.REFILL_REMINDER,
                               {"msg": "Refill 1"}, caller="pharmacy")
    facade.accept_notification("r1", NotificationType.REFILL_REMINDER,
                               {"msg": "Refill 2"}, caller="pharmacy")
    facade.accept_notification("r1", NotificationType.MARKETING,
                               {"promo": "Deal"}, caller="marketing")

    facade.drain_pipeline(NotificationType.REFILL_REMINDER)
    facade.drain_pipeline(NotificationType.MARKETING)

    summary = facade.get_summary_report()
    refill_report = facade.get_report_by_type(NotificationType.REFILL_REMINDER)
    marketing_report = facade.get_report_by_type(NotificationType.MARKETING)
    pharmacy_report = facade.get_report_by_caller("pharmacy")

    # ── Print results table ────────────────────────────────────────
    print()
    print("=" * 110)
    print(f"{'Case':<30} {'Patient':<18} {'Type':<20} {'Channel':<9} {'Caller':<12} {'Outcome':<15}")
    print("-" * 110)
    for r in rows:
        print(f"{r['Case']:<30} {r['Patient']:<18} {r['Type']:<20} {r['Channel']:<9} {r['Caller']:<12} {r['Outcome']:<15}")
    print("=" * 110)

    # ── Print reports table ────────────────────────────────────────
    print()
    print("=" * 70)
    print("REPORTS (Case 13)")
    print("-" * 70)

    def print_report(title, report):
        counts_str = ", ".join(f"{k.value}={v}" for k, v in sorted(report.items(), key=lambda x: x[0].value))
        print(f"  {title:<40} {counts_str}")

    print_report("Summary (all)", summary)
    print_report("By type: refill_reminder", refill_report)
    print_report("By type: marketing", marketing_report)
    print_report("By caller: pharmacy", pharmacy_report)
    print("=" * 70)
    print()


def from_models_Patient(pid, name):
    from notification_service.models import Patient
    return Patient(patient_id=pid, name=name)


if __name__ == "__main__":
    run_demo()
