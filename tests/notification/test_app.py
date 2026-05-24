import unittest
from fastapi.testclient import TestClient

from notification_service.app import app, facade
from notification_service.facade import build_facade
import notification_service.app as app_module


class TestNotificationAPI(unittest.TestCase):
    def setUp(self):
        app_module.facade = build_facade()
        self.client = TestClient(app)

    def tearDown(self):
        app_module.facade = build_facade()

    def test_create_notification(self):
        resp = self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {"msg": "Your refill is ready"},
            "caller": "pharmacy",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("notification_id", data)
        self.assertEqual(data["patient_id"], "p1")
        self.assertEqual(data["notification_type"], "refill_reminder")
        self.assertEqual(data["status"], "accepted")
        self.assertEqual(data["channel"], "sms")

    def test_create_notification_invalid_type(self):
        resp = self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "invalid_type",
            "payload": {},
        })
        self.assertEqual(resp.status_code, 422)

    def test_register_patient(self):
        resp = self.client.post("/patient/register", json={
            "patient_id": "p1",
            "name": "Alice",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["patient_id"], "p1")
        self.assertEqual(data["name"], "Alice")

    def test_set_and_get_preferences(self):
        self.client.post("/patient/preferences", json={
            "patient_id": "p1",
            "preferred_channel": "email",
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
            "opted_out_types": ["marketing"],
        })

        resp = self.client.get("/patient/p1/preferences")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["preferred_channel"], "email")
        self.assertEqual(data["quiet_hours_start"], "22:00")
        self.assertEqual(data["quiet_hours_end"], "07:00")
        self.assertIn("marketing", data["opted_out_types"])

    def test_get_preferences_not_found(self):
        resp = self.client.get("/patient/unknown/preferences")
        self.assertEqual(resp.status_code, 404)

    def test_process_empty_queue(self):
        resp = self.client.post("/pipeline/process/refill_reminder")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertFalse(data["processed"])
        self.assertIsNone(data["notification"])

    def test_full_pipeline_via_api(self):
        self.client.post("/patient/register", json={"patient_id": "p1", "name": "Alice"})

        create_resp = self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {"msg": "Refill ready"},
            "caller": "pharmacy",
        })
        self.assertEqual(create_resp.status_code, 200)

        process_resp = self.client.post("/pipeline/process/refill_reminder")
        self.assertTrue(process_resp.json()["processed"])

        send_resp = self.client.post("/pipeline/send/refill_reminder")
        self.assertTrue(send_resp.json()["processed"])

        notifs_resp = self.client.get("/notifications", params={"patient_id": "p1"})
        notifs = notifs_resp.json()["notifications"]
        self.assertEqual(len(notifs), 1)
        self.assertEqual(notifs[0]["status"], "sent")

    def test_drain_pipeline(self):
        for i in range(3):
            self.client.post("/notification/create", json={
                "patient_id": "p1",
                "notification_type": "refill_reminder",
                "payload": {"msg": f"Refill {i}"},
            })

        resp = self.client.post("/pipeline/drain/refill_reminder")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(len(data["notifications"]) > 0)

    def test_report_by_type(self):
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {"msg": "test"},
        })
        self.client.post("/pipeline/drain/refill_reminder")

        resp = self.client.get("/report/type/refill_reminder")
        self.assertEqual(resp.status_code, 200)
        counts = resp.json()["counts"]
        self.assertIn("accepted", counts)
        self.assertEqual(counts["accepted"], 1)

    def test_report_by_caller(self):
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {"msg": "test"},
            "caller": "pharmacy_system",
        })
        self.client.post("/pipeline/drain/refill_reminder")

        resp = self.client.get("/report/caller/pharmacy_system")
        self.assertEqual(resp.status_code, 200)
        counts = resp.json()["counts"]
        self.assertEqual(counts.get("accepted", 0), 1)

    def test_report_summary(self):
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {"msg": "test"},
        })
        self.client.post("/pipeline/drain/refill_reminder")

        resp = self.client.get("/report/summary")
        self.assertEqual(resp.status_code, 200)
        counts = resp.json()["counts"]
        self.assertIn("accepted", counts)
        self.assertIn("sent", counts)

    def test_opt_out_reflected_in_report(self):
        self.client.post("/patient/preferences", json={
            "patient_id": "p1",
            "opted_out_types": ["marketing"],
        })
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "marketing",
            "payload": {"promo": "deal"},
        })
        self.client.post("/pipeline/drain/marketing")

        resp = self.client.get("/report/type/marketing")
        counts = resp.json()["counts"]
        self.assertEqual(counts.get("opted_out", 0), 1)

    def test_get_all_notifications(self):
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {},
        })
        self.client.post("/notification/create", json={
            "patient_id": "p2",
            "notification_type": "marketing",
            "payload": {},
        })
        resp = self.client.get("/notifications")
        self.assertEqual(len(resp.json()["notifications"]), 2)

    def test_get_notifications_by_type(self):
        self.client.post("/notification/create", json={
            "patient_id": "p1",
            "notification_type": "refill_reminder",
            "payload": {},
        })
        self.client.post("/notification/create", json={
            "patient_id": "p2",
            "notification_type": "marketing",
            "payload": {},
        })
        resp = self.client.get("/notifications", params={"notification_type": "refill_reminder"})
        notifs = resp.json()["notifications"]
        self.assertEqual(len(notifs), 1)
        self.assertEqual(notifs[0]["notification_type"], "refill_reminder")


if __name__ == "__main__":
    unittest.main()
