from email.message import Message
from http.client import IncompleteRead, RemoteDisconnected
from unittest.mock import MagicMock, patch

import pytest

from communication_journal_site.http_client import HttpClient, HttpClientError


@pytest.mark.parametrize("failure", [RemoteDisconnected("lost response"), IncompleteRead(b"partial")])
def test_interrupted_download_retries_within_budget(failure):
    response = MagicMock()
    response.__enter__.return_value = response
    response.headers = Message()
    response.read.return_value = b"complete"
    with patch("communication_journal_site.http_client.urlopen", side_effect=[failure, response]) as get, \
         patch("communication_journal_site.http_client.time.sleep") as sleep:
        assert HttpClient(max_attempts=2).get_text("https://example.org/feed").body == "complete"
        assert get.call_count == 2
        sleep.assert_called_once_with(1)


def test_exhausted_connection_errors_are_reported():
    with patch("communication_journal_site.http_client.urlopen", side_effect=RemoteDisconnected("lost response")) as get, \
         patch("communication_journal_site.http_client.time.sleep"):
        with pytest.raises(HttpClientError, match="lost response"):
            HttpClient(max_attempts=2).get_text("https://example.org/feed")
        assert get.call_count == 2
