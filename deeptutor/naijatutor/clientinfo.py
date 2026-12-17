"""Per-connection client identity (hashed device + network) for quota checks.

HTTP routes build a :class:`~deeptutor.naijatutor.access.Caller` directly; the
chat WebSocket installs this context once at connect time so the AI-question
quota hook in the turn pipeline can apply device and network caps too.
"""

from __future__ import annotations

from contextvars import ContextVar
import ipaddress
from typing import Any, Collection

from deeptutor.naijatutor.access import device_fingerprint, network_fingerprint

CLIENT_IP_HEADER = "x-naijatutor-client-ip"
DEVICE_HEADER = "x-naijatutor-device"

_client: ContextVar[tuple[str, str]] = ContextVar("naijatutor_client", default=("", ""))


def client_ip(conn: Any, trusted_proxies: Collection[str]) -> str:
    """Real client IP. The proxy-supplied header is honoured only from a trusted frontend peer.

    ``trusted_proxies`` comes from the API layer (``AUTH_TRUSTED_FRONTEND_PROXY_IPS``).
    """
    client = getattr(conn, "client", None)
    peer = getattr(client, "host", "") or ""
    try:
        peer_ip = str(ipaddress.ip_address(peer))
    except ValueError:
        return ""
    forwarded = (getattr(conn, "headers", {}) or {}).get(CLIENT_IP_HEADER, "")
    if forwarded and peer_ip in trusted_proxies:
        try:
            return str(ipaddress.ip_address(forwarded.strip()))
        except ValueError:
            return peer_ip
    return peer_ip


def device_id(conn: Any) -> str:
    headers = getattr(conn, "headers", {}) or {}
    params = getattr(conn, "query_params", {}) or {}
    return headers.get(DEVICE_HEADER) or params.get("nt_device") or ""


def install(conn: Any, trusted_proxies: Collection[str]) -> None:
    try:
        ip = client_ip(conn, trusted_proxies)
        _client.set((device_fingerprint(device_id(conn)), network_fingerprint(ip)))
    except Exception:  # identity hints are best-effort; never block a connection
        _client.set(("", ""))


def current() -> tuple[str, str]:
    return _client.get()
