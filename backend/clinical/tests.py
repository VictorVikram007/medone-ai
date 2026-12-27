from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Consultation, Patient

User = get_user_model()


class RoleIsolationTests(APITestCase):
    def setUp(self):
        self.p1 = User.objects.create_user(
            email="p1@example.com", password="pw123456", name="Patient One", role="patient"
        )
        self.p2 = User.objects.create_user(
            email="p2@example.com", password="pw123456", name="Patient Two", role="patient"
        )
        self.rec1 = Patient.objects.create(user=self.p1, name="Patient One", mrn="MRN-T1", age=30, gender="Male")
        self.rec2 = Patient.objects.create(user=self.p2, name="Patient Two", mrn="MRN-T2", age=40, gender="Female")
        Consultation.objects.create(
            title="Checkup", patient_name="Patient One", patient=self.rec1,
            doctor="Dr. X", date="July 1, 2024", time="10:00 AM", status="planned",
        )

    def _auth(self, email):
        # Clerk owns identity now; simplejwt Bearer tokens no longer
        # authenticate. Authenticate directly as the user under test.
        self.client.force_authenticate(user=User.objects.get(email=email))

    def test_patient_sees_only_own_record(self):
        self._auth("p1@example.com")
        resp = self.client.get("/api/patients/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        names = [p["name"] for p in resp.json()["results"]]
        self.assertEqual(names, ["Patient One"])

    def test_patient_cannot_read_other_patient_record(self):
        self._auth("p1@example.com")
        resp = self.client.get(f"/api/patients/{self.rec2.id}/")
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_patient_sees_only_own_consultations(self):
        self._auth("p2@example.com")
        resp = self.client.get("/api/consultations/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.json()["results"], [])


class MessageTests(APITestCase):
    def setUp(self):
        from .models import Doctor

        self.pu = User.objects.create_user(email="mp@example.com", password="pw123456", name="Pat", role="patient")
        self.other = User.objects.create_user(email="mo@example.com", password="pw123456", name="Oth", role="patient")
        self.du = User.objects.create_user(email="md@example.com", password="pw123456", name="Dr. M", role="doctor")
        self.doc = Doctor.objects.create(user=self.du, name="Dr. M", speciality="GP", hospital_name="H", city="Chennai", verification_status="approved")
        self.pat = Patient.objects.create(user=self.pu, name="Pat", mrn="MRN-M1", age=30, gender="Male")
        self.stranger = Patient.objects.create(user=self.other, name="Oth", mrn="MRN-M2", age=30, gender="Male")
        Consultation.objects.create(title="C", patient_name="Pat", patient=self.pat, doctor_ref=self.doc,
                                    doctor="Dr. M", date="d", time="t", status="planned")

    def test_round_trip_and_isolation(self):
        self.client.force_authenticate(self.du)
        r = self.client.post("/api/messages/", {"patient": self.pat.id, "body": "Take rest"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        # Doctor cannot message a patient they never consulted.
        r = self.client.post("/api/messages/", {"patient": self.stranger.id, "body": "hi"}, format="json")
        self.assertEqual(r.status_code, 403)

        self.client.force_authenticate(self.pu)
        r = self.client.post("/api/messages/", {"doctor": self.doc.id, "body": "Thanks doctor"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        msgs = self.client.get(f"/api/messages/?doctor={self.doc.id}").json()
        self.assertEqual([m["senderRole"] for m in msgs], ["doctor", "patient"])

        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/messages/").json(), [])
