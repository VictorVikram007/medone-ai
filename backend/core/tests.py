from rest_framework import status
from rest_framework.test import APITestCase


class HealthEndpointTests(APITestCase):
    def test_health_returns_ok(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {"status": "ok"})


class SchemaEndpointTests(APITestCase):
    def test_schema_is_served(self):
        response = self.client.get("/api/schema/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class DemoUserAuthenticationTests(APITestCase):
    """Prototype login bypass (core.authentication.DemoUserAuthentication)."""

    def _auth(self, role=None):
        from rest_framework.test import APIRequestFactory

        from core.authentication import DemoUserAuthentication

        headers = {"HTTP_X_DEMO_ROLE": role} if role else {}
        return DemoUserAuthentication().authenticate(APIRequestFactory().get("/", **headers))

    def test_picks_seeded_account_by_role_and_defaults_to_patient(self):
        from django.contrib.auth import get_user_model

        User = get_user_model()
        patient = User.objects.create_user(email="patient@arogya.test", password="x", name="P", role="patient")
        doctor = User.objects.create_user(email="doctor@arogya.test", password="x", name="D", role="doctor")
        self.assertEqual(self._auth()[0], patient)
        self.assertEqual(self._auth("Doctor")[0], doctor)

    def test_unknown_role_or_unseeded_account_is_anonymous(self):
        self.assertIsNone(self._auth("bogus"))
        self.assertIsNone(self._auth("admin"))  # not seeded in this test DB
