import unittest
from unittest.mock import patch

from backend.security import URLSecurityError, _validate_url_shape, validate_public_url


class URLSecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_rejects_non_http_schemes(self):
        with self.assertRaises(URLSecurityError):
            _validate_url_shape("file:///etc/passwd")

    def test_rejects_credentials_and_nonstandard_ports(self):
        with self.assertRaises(URLSecurityError):
            _validate_url_shape("https://user:pass@example.com/rom.zip")
        with self.assertRaises(URLSecurityError):
            _validate_url_shape("https://example.com:8443/rom.zip")

    async def test_rejects_loopback_literal(self):
        with self.assertRaises(URLSecurityError):
            await validate_public_url("http://127.0.0.1/rom.zip")

    async def test_rejects_private_dns_answer(self):
        fake_records = [(None, None, None, None, ("10.0.0.8", 443))]
        with patch("backend.security.socket.getaddrinfo", return_value=fake_records):
            with self.assertRaises(URLSecurityError):
                await validate_public_url("https://firmware.example/rom.zip")


if __name__ == "__main__":
    unittest.main()
  
