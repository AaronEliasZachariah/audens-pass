"""Private device authorization for the Audens Pass HTTPS QA portal.

The owner supplies the code display. The broker serializes reads and calls
close() when the local grant ends. Neither code nor device leaves this boundary.
"""

from collections.abc import Callable
from contextlib import closing
from http.client import HTTPSConnection
import json
import re
import ssl
import time
from urllib.parse import urlsplit

from .contract import Result, valid_counts

ORIGIN = "https://audens-pass-qa.aaronzach11.workers.dev"
_MAX_BODY = 2048
_CODE = re.compile(r"[A-HJ-NP-Z2-9]{4}(?:-[A-HJ-NP-Z2-9]{4}){2}")
_DEVICE = re.compile(r"[A-Za-z0-9_-]{43}")
_ALIAS = re.compile(r"qa-reader|reader-[0-9a-f]{16}")


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError
    return data


def _post(operation, device=None):
    """Only direct TLS to the compiled-in host. No redirect or cookie handling."""
    if operation not in ("start", "poll", "read", "revoke"):
        raise ValueError
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if operation != "start":
        if not _DEVICE.fullmatch(device):
            raise ValueError
        headers["Authorization"] = "Bearer " + device
    host = urlsplit(ORIGIN).hostname
    if not host or ORIGIN != "https://" + host:
        raise ValueError
    with closing(
        HTTPSConnection(host, timeout=6, context=ssl.create_default_context())
    ) as conn:
        conn.set_debuglevel(0)
        conn.request("POST", "/api/device/" + operation, b"{}", headers)
        with conn.getresponse() as response:
            if (
                response.status not in (200, 202, 410)
                or response.getheader("Location") is not None
                or response.getheader("Set-Cookie") is not None
                or response.getheader("Cache-Control", "").lower() != "no-store"
                or response.getheader("Content-Type", "")
                .partition(";")[0]
                .strip()
                .lower()
                != "application/json"
            ):
                raise ValueError
            length = response.length
            if length is not None and not 0 < length <= _MAX_BODY:
                raise ValueError
            raw = response.read(_MAX_BODY + 1)
            if len(raw) > _MAX_BODY or (length is not None and len(raw) != length):
                raise ValueError
            data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
            if not isinstance(data, dict):
                raise ValueError
            return response.status, data


class ConnectedReader:
    """One approval transaction per local grant, with no implicit renewal."""

    def __init__(self, on_code: Callable[[str], None]):
        self.permitted = lambda: True
        self._on_code = on_code
        self._reset()

    def _reset(self):
        self._device = None
        self._account = None
        self._terminal = None
        self._next_poll = 0.0
        self._expires = None

    def _active(self):
        if not self.permitted():
            raise PermissionError
        if self._expires is not None and time.monotonic() >= self._expires:
            raise _Expired

    def _exchange(self, operation):
        self._active()
        start = time.monotonic()
        status, data = _post(operation, self._device)
        if status == 410 and operation != "start":
            raise _Expired
        if status == 200 and operation in ("start", "poll"):
            if operation == "start" and _DEVICE.fullmatch(data["device"]):
                # Keep the handle for revocation even if the local grant was
                # withdrawn or the code display fails during the round trip.
                self._device = data["device"]
            lifetime = data["expiresIn"]
            if type(lifetime) is not int or not 1 <= lifetime <= 300:
                raise ValueError
            self._active()
            self._expires = start + lifetime
        self._active()
        return status, data

    def _verify(self) -> Result:
        if self._device is None:
            status, data = self._exchange("start")
            if (
                status != 200
                or self._device is None
                or set(data) != {"device", "code", "expiresIn"}
                or not _CODE.fullmatch(data["code"])
            ):
                raise ValueError
            self._on_code(data["code"])
            return "owner_signin_required"

        if self._account is None:
            self._active()
            if time.monotonic() < self._next_poll:
                return "owner_signin_required"
            status, data = self._exchange("poll")
            if status == 202 and data == {"state": "pending"}:
                self._next_poll = time.monotonic() + 3
                return "owner_signin_required"
            if (
                status != 200
                or set(data) != {"state", "account", "expiresIn"}
                or data["state"] != "approved"
                or not _ALIAS.fullmatch(data["account"])
            ):
                raise ValueError
            self._account = data["account"]

        status, data = self._exchange("read")
        if (
            status != 200
            or set(data)
            != {"account", "tenant", "environment", "state", "build", "passed", "total"}
            or data["account"] != self._account
            or data["tenant"] != "lab"
            or data["environment"] != "sandbox"
        ):
            raise ValueError
        result = data["state"], data["build"], data["passed"], data["total"]
        if not valid_counts(*result):
            raise ValueError
        return result

    def read(self) -> Result:
        if self._terminal is None:
            try:
                result = self._verify()
                self._active()
                return result
            except _Expired:
                self._terminal = "site_expired"
            except Exception:
                self._terminal = "unverified"
        return self._terminal

    def close(self):
        # Revocation must also work after permitted() has become false.
        try:
            if self._device is None:
                return
            if _post("revoke", self._device) == (200, {"state": "revoked"}):
                return
        except Exception:
            pass
        finally:
            self._reset()
        # The broker quarantines this reader on uncertain remote cleanup.
        raise RuntimeError("Portal revocation could not be verified")


class _Expired(Exception):
    pass
