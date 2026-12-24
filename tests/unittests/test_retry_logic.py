import unittest
from unittest.mock import MagicMock, patch
import time
from requests.models import Response
from tap_outreach import client


class Mockresponse(Response):
    def __init__(self, status_code):
        super().__init__()
        self.status_code = status_code
        self.headers = {"x-ratelimit-reset": time.time()}

    def raise_for_status(self):
        pass


class TestRetryLogic(unittest.TestCase):
    """A set of unit tests to ensure that the retry logic work as expected"""

    @patch("tap_outreach.client.OutreachClient.refresh")
    @patch("tap_outreach.client.requests.Session.request")
    def test_retries_on_5XX(self, mock_session_request, _):
        """`OutreachClient.get()` calls a `request` method,to make a request to the API.
        We set the mock response status code to `500`.

        We expect the tap to retry this request up to 5 times, which is
        the current hard coded `max_tries` value.
        """

        # Create the mock and force the function to throw an error
        mock_session_request.return_value = Mockresponse(status_code=500)
        mocked_config = {
            "start_date": "2019-01-01T00:00:00Z",
            "client_id": "mock_client",
            "client_secret": "mock_secret",
            "redirect_uri": "mock_uri",
            "refresh_token": "mock_token",
            "request_timeout": 5,
        }

        # Initialize the object and call `get()`
        outreach_object = client.OutreachClient(mocked_config)
        with self.assertRaises(client.Server5xxError):
            outreach_object.get("mock_url", "mock_path")
        # 5 is the max tries specified in the tap
        self.assertEqual(5, mock_session_request.call_count)

    @patch("tap_outreach.client.OutreachClient.refresh")
    @patch("tap_outreach.client.OutreachClient.sleep_for_reset_period")
    @patch("tap_outreach.client.requests.Session.request")
    def test_retries_on_429(self, mock_session_request, *args):
        """`OutreachClient.get()` calls a `request` method,to make a request to the API.
        We set the mock response status code to `429`. Checks the execution on reaching
        rate limit.

        We expect the tap to retry this request up to 5 times, which is
        the current hard coded `max_tries` value.
        """

        # Create the mock and force the function to throw an error
        mock_session_request.return_value = Mockresponse(status_code=429)
        mocked_config = {
            "start_date": "2019-01-01T00:00:00Z",
            "client_id": "mock_client",
            "client_secret": "mock_secret",
            "redirect_uri": "mock_uri",
            "refresh_token": "mock_token",
            "request_timeout": 5,
        }

        # Initialize the object and call `get()`
        outreach_object = client.OutreachClient(mocked_config)
        with self.assertRaises(client.RateLimitError):
            outreach_object.get("mock_url", "mock_path")
        # 5 is the max tries specified in the tap
        self.assertEqual(5, mock_session_request.call_count)

    @patch("tap_outreach.client.OutreachClient.refresh")
    @patch("tap_outreach.client.OutreachClient.sleep_for_reset_period")
    @patch("tap_outreach.client.requests.Session.request")
    def test_retries_on_404(self, mock_session_request, *args):
        """`OutreachClient.get()` calls a `request` method,to make a request to the API.
        We set the mock response status code to `404`. Checks the execution on reaching
        rate limit.

        We expect the tap to retry this request up to 1 times, which is
        the current hard coded `max_tries` value.
        """

        # Create the mock and force the function to throw an error
        mock_session_request.return_value = Mockresponse(status_code=404)
        mocked_config = {
            "start_date": "2019-01-01T00:00:00Z",
            "client_id": "mock_client",
            "client_secret": "mock_secret",
            "redirect_uri": "mock_uri",
            "refresh_token": "mock_token",
            "request_timeout": 5,
        }

        # Initialize the object and call `get()`
        outreach_object = client.OutreachClient(mocked_config)
        with self.assertRaises(Exception):
            outreach_object.get("mock_url", "mock_path")
        # 5 is the max tries specified in the tap
        self.assertEqual(1, mock_session_request.call_count)

    @patch("tap_outreach.client.OutreachClient.refresh")
    @patch("tap_outreach.client.requests.Session.request")
    def test_raises_forbidden_error_on_403(self, mock_session_request, _):
        """`OutreachClient.get()` raises `OutreachForbiddenError` when the API
        returns a 403 Forbidden response.
        """
        mock_session_request.return_value = Mockresponse(status_code=403)
        mocked_config = {
            "start_date": "2019-01-01T00:00:00Z",
            "client_id": "mock_client",
            "client_secret": "mock_secret",
            "redirect_uri": "mock_uri",
            "refresh_token": "mock_token",
            "request_timeout": 5,
        }

        outreach_object = client.OutreachClient(mocked_config)
        with self.assertRaises(client.OutreachForbiddenError):
            outreach_object.get("mock_url", "mock_path")

    @patch("tap_outreach.client.OutreachClient.refresh")
    @patch("tap_outreach.client.requests.Session.request")
    def test_no_retry_on_403(self, mock_session_request, _):
        """`OutreachClient.get()` does not retry on a 403 Forbidden response.
        Unlike 5xx or 429 errors, a 403 is not a transient error — the request
        should fail immediately after a single attempt.
        """
        mock_session_request.return_value = Mockresponse(status_code=403)
        mocked_config = {
            "start_date": "2019-01-01T00:00:00Z",
            "client_id": "mock_client",
            "client_secret": "mock_secret",
            "redirect_uri": "mock_uri",
            "refresh_token": "mock_token",
            "request_timeout": 5,
        }

        outreach_object = client.OutreachClient(mocked_config)
        with self.assertRaises(client.OutreachForbiddenError):
            outreach_object.get("mock_url", "mock_path")
        # Must be exactly 1 — 403 should not trigger any retry
        self.assertEqual(1, mock_session_request.call_count)


class TestTokenRefresh(unittest.TestCase):
    """Unit tests for the access token refresh (authentication check)."""

    CONFIG = {
        "start_date": "2019-01-01T00:00:00Z",
        "client_id": "mock_client",
        "client_secret": "mock_secret",
        "redirect_uri": "mock_uri",
        "refresh_token": "mock_token",
    }

    @staticmethod
    def _token_response(status_code, body):
        return MagicMock(status_code=status_code, text=str(body), json=lambda: body)

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_success(self, mock_session_request):
        mock_session_request.return_value = self._token_response(
            200, {"access_token": "abc", "expires_in": 7200})
        outreach_object = client.OutreachClient(self.CONFIG)
        outreach_object.refresh()
        self.assertEqual(1, mock_session_request.call_count)

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_invalid_credentials_raises_auth_error(self, mock_session_request):
        mock_session_request.return_value = self._token_response(
            400, {"error": "invalid_grant"})
        outreach_object = client.OutreachClient(self.CONFIG)
        with self.assertRaises(client.OutreachAuthError) as ctx:
            outreach_object.refresh()
        self.assertIn("400", str(ctx.exception))
        self.assertIn("invalid_grant", str(ctx.exception))

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_missing_access_token_raises_auth_error(self, mock_session_request):
        mock_session_request.return_value = self._token_response(200, {})
        outreach_object = client.OutreachClient(self.CONFIG)
        with self.assertRaises(client.OutreachAuthError):
            outreach_object.refresh()

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_malformed_response_raises_auth_error(self, mock_session_request):
        outreach_object = client.OutreachClient(self.CONFIG)
        for body in (None, [], {"access_token": "abc"}):
            mock_session_request.return_value = self._token_response(200, body)
            with self.assertRaises(client.OutreachAuthError):
                outreach_object.refresh()

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_error_does_not_leak_tokens(self, mock_session_request):
        outreach_object = client.OutreachClient(self.CONFIG)
        mock_session_request.return_value = self._token_response(
            200, {"access_token": "SECRET_ACCESS", "refresh_token": "SECRET_REFRESH"})
        with self.assertRaises(client.OutreachAuthError) as ctx:
            outreach_object.refresh()
        self.assertNotIn("SECRET", str(ctx.exception))

        mock_session_request.return_value = self._token_response(
            400, {"error": "invalid_grant", "error_description": "expired", "refresh_token": "SECRET_REFRESH"})
        with self.assertRaises(client.OutreachAuthError) as ctx:
            outreach_object.refresh()
        self.assertIn("invalid_grant", str(ctx.exception))
        self.assertNotIn("SECRET", str(ctx.exception))

        mock_session_request.return_value = self._token_response(
            401, {"errors": [{"title": "Unauthorized"}], "refresh_token": "SECRET_REFRESH"})
        with self.assertRaises(client.OutreachAuthError) as ctx:
            outreach_object.refresh()
        self.assertIn("Unauthorized", str(ctx.exception))
        self.assertNotIn("SECRET", str(ctx.exception))

    @patch("tap_outreach.client.requests.Session.request")
    def test_refresh_5xx_raises_server_error(self, mock_session_request):
        mock_session_request.return_value = self._token_response(503, {})
        outreach_object = client.OutreachClient(self.CONFIG)
        with self.assertRaises(client.Server5xxError):
            outreach_object.refresh()

    @patch("tap_outreach.client.requests.Session.request")
    def test_auth_error_is_not_retried(self, mock_session_request):
        mock_session_request.return_value = self._token_response(
            401, {"error": "invalid_client"})
        outreach_object = client.OutreachClient(self.CONFIG)
        with self.assertRaises(client.OutreachAuthError):
            outreach_object.get(path="stages")
        self.assertEqual(1, mock_session_request.call_count)
