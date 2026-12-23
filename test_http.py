"""Проверки транспорта без сети. Запуск из родительской папки: python -m unittest ppltrades.test_http"""

import unittest
import urllib.request
from email.message import Message
from io import BytesIO
from unittest.mock import patch
from urllib.response import addinfourl

from .config import ClientConfig
from .exceptions import BadRequestError
from .http import HttpClient


def response(status, location=None):
    headers = Message()
    if location:
        headers["Location"] = location
    result = addinfourl(BytesIO(b'{"ok":true}'), headers, "https://example.org/", status)
    result.msg = "test"
    return result


class TransportTests(unittest.TestCase):
    def test_invalid_base_url(self):
        for url in ("http://example.org", "file:///tmp", "//example.org", "https:///empty",
                    "https://user:pass@example.org", "https://example.org:99999",
                    "https://example.org?x=1", "https://example.org#fragment", "https://bad host"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ClientConfig(base_url=url)

    def test_mutated_config(self):
        config = ClientConfig()
        client = HttpClient(config)
        config.base_url = "http://example.org"
        with patch.object(client._opener, "open") as send:
            with self.assertRaises(ValueError):
                client.request("GET", "/v1/api/shop", auth=True, bearer="dummy")
            send.assert_not_called()

    def test_custom_https_server(self):
        client = HttpClient(ClientConfig(base_url="https://example.org:8443/api/"))
        with patch.object(urllib.request.HTTPSHandler, "https_open", return_value=response(200)) as send:
            result = client.request("GET", "/v1/api/shop", auth=True, bearer="dummy")
        self.assertEqual(result, {"ok": True})
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.org:8443/api/v1/api/shop")
        self.assertEqual(request.get_header("Authorization"), "Bearer dummy")

    def test_no_second_request_on_redirect(self):
        client = HttpClient(ClientConfig(base_url="https://example.org"))
        for code in (301, 302, 303, 307, 308):
            for location in ("https://other.example/", "http://example.org/", "/other"):
                for method, auth in (("GET", False), ("GET", True), ("POST", True)):
                    with self.subTest(code=code, location=location, method=method, auth=auth):
                        with patch.object(urllib.request.HTTPSHandler, "https_open",
                                          side_effect=[response(code, location)]) as send, \
                                patch.object(urllib.request.HTTPHandler, "http_open") as insecure:
                            with self.assertRaises(BadRequestError) as error:
                                client.request(method, "/v1/test", auth=auth, bearer="dummy",
                                               body={} if method == "POST" else None)
                            self.assertEqual(error.exception.status, code)
                            send.assert_called_once()
                            insecure.assert_not_called()
