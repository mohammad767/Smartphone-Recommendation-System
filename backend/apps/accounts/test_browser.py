from unittest.mock import patch
from django.test import override_settings
from rest_framework.test import APITestCase, APIClient


class SessionTests(APITestCase):
    @override_settings(OTP_SENDER="test.sender")
    @patch("apps.accounts.services.otp.import_string")
    def test_browser_session(self, sender):
        client = APIClient(enforce_csrf_checks=True)
        url = "/auth/session/"
        token = client.get(url).json()["csrf"]
        ticket = client.post("/auth/request-otp/", {"phone": "09122111111"}).json()
        ticket["otp"] = sender.return_value.call_args.args[1]
        self.assertEqual(client.post(url, ticket).status_code, 403)
        signed = client.post(url, ticket, HTTP_X_CSRFTOKEN=token).json()
        self.assertEqual(signed["user"]["phone"], "09122111111")
        self.assertEqual(client.get("/auth/profile/").status_code, 200)
        self.assertEqual(
            client.patch(
                "/auth/profile/", {"full_name": "Test"}, format="json"
            ).status_code,
            403,
        )
        headers = {"HTTP_X_CSRFTOKEN": signed["csrf"]}
        self.assertEqual(
            client.patch(
                "/auth/profile/", {"full_name": "Test"}, format="json", **headers
            ).status_code,
            200,
        )
        self.assertEqual(
            client.post(
                "/user/preferences/", {"camera_weight": 60}, **headers
            ).status_code,
            200,
        )
        self.assertIsNone(client.delete(url, **headers).json()["user"])
        self.assertEqual(client.get("/auth/profile/").status_code, 401)
