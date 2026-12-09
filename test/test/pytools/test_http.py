# Copyright (C) 2019-2026 Boston Consulting Group

"""
Tests of the flow.util module.
"""

import http.client
import logging
from unittest.mock import Mock, patch

import pytest

from pytools.http import fetch_url

log = logging.getLogger(__name__)


# noinspection HttpUrlsUsage
def test_fetch_url() -> None:
    """
    Test that the content of a successful response is returned.

    The HTTP connection is mocked, so the test runs offline and deterministically. The
    mock responds only to the expected path, which verifies that the URL is split
    correctly into host and path.
    """
    # Example URL
    example_url = "http://www.example.com/my_test"

    with patch("http.client.HTTPConnection") as mock_http_connection:
        # Mock the response object
        mock_response = Mock()
        mock_response.read.return_value = b"<!doctype html><html>...</html>\n"
        mock_response.status = http.client.OK

        # Set up the mock connection object
        mock_conn = Mock()
        mock_conn.getresponse.return_value = mock_response
        mock_http_connection.return_value = mock_conn

        # Configure the mock connection to return the mock response based on the URL
        def mock_request() -> Mock | None:
            if mock_conn.request.call_args[0][1] == "/my_test":
                return mock_response
            return None

        mock_conn.getresponse.side_effect = mock_request

        # Call fetch_url and run assertion on returned data
        data = fetch_url(example_url)
        assert data is not None
        assert len(data) > 0
        assert data.startswith(b"<!doctype html>")
        assert data.endswith(b"</html>\n")


# noinspection HttpUrlsUsage
def test_fetch_url_403() -> None:
    """
    Test that a failed request raises an exception with the status and the URL.

    The HTTP connection is mocked as in :func:`test_fetch_url`. The test ensures that an
    error status is reported, and not swallowed and returned as empty data.
    """
    # Non-existent example URL
    example_url = "http://example.com/nonexistent"

    with patch("http.client.HTTPConnection") as mock_http_connection:
        # Create a mock HTTPConnection instance
        mock_conn = mock_http_connection.return_value

        # Create a mock response with status code 403
        mock_response = Mock()
        mock_response.status = 403

        # Configure the mock to return the mock response based on the URL
        def mock_request() -> Mock | None:
            if mock_conn.request.call_args[0][1] == "/nonexistent":
                return mock_response
            return None

        mock_conn.getresponse.side_effect = mock_request

        # Assert that the HTTPException is raised with the correct message
        with pytest.raises(
            http.client.HTTPException,
            match=(
                r"^Request failed with status code 403: http://example\.com/"
                r"nonexistent$"
            ),
        ):
            fetch_url(example_url)
