"""Network-boundary validation for user-supplied firmware URLs."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx


class URLSecurityError(ValueError):
    pass


ALLOWED_PORTS = {80, 443}
MAX_REDIRECTS = 5


def _validate_url_shape(url: str) -> tuple[str, int]:
    try:
        parsed = urlsplit(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise URLSecurityError("The firmware URL is malformed.") from exc

    if parsed.scheme not in {"http", "https"}:
        raise URLSecurityError("Only HTTP and HTTPS firmware URLs are allowed.")
    if not parsed.hostname or parsed.username or parsed.password:
        raise URLSecurityError("The firmware URL must have a hostname and cannot contain credentials.")
    if port not in ALLOWED_PORTS:
        raise URLSecurityError("Only standard HTTP (80) and HTTPS (443) ports are allowed.")

    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith((".localhost", ".local", ".internal")):
        raise URLSecurityError("Local and internal network addresses are not allowed.")
    return host, port


async def validate_public_url(url: str) -> None:
    """Reject literal or DNS-resolved non-public destinations before connecting."""
    host, port = _validate_url_shape(url)
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            records = await __import__("asyncio").to_thread(
                socket.getaddrinfo, host, port, type=socket.SOCK_STREAM
            )
        except OSError as exc:
            raise URLSecurityError("The firmware hostname could not be resolved.") from exc
        addresses = []
        for record in records:
            try:
                addresses.append(ipaddress.ip_address(record[4][0].split("%", 1)[0]))
            except ValueError:
                continue

    if not addresses:
        raise URLSecurityError("The firmware hostname has no usable IP address.")
    if any(not address.is_global for address in addresses):
        raise URLSecurityError("Firmware URLs resolving to private, loopback, link-local, or reserved addresses are blocked.")


async def safe_request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    """Request a public URL and validate every redirect destination."""
    current = url
    for redirect_count in range(MAX_REDIRECTS + 1):
        await validate_public_url(current)
        response = await client.request(method, current, headers=headers, follow_redirects=False)
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response
        location = response.headers.get("location")
        if not location:
            raise URLSecurityError("The firmware host returned an invalid redirect.")
        current = urljoin(current, location)
        if redirect_count == MAX_REDIRECTS:
            raise URLSecurityError("The firmware URL redirected too many times.")
        if response.status_code == 303:
            method = "GET"
    raise URLSecurityError("Unable to safely reach the firmware URL.")
