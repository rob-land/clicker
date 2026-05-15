"""Shared pytest fixtures + mock-urlopen for ECP tests.

Roku ECP is plain HTTP on port 8060 — mocking `urllib.request.urlopen`
is enough to drive every endpoint. We don't need a real Roku.

Android TV and Apple TV protocols use third-party libraries
(`androidtvremote2`, `pyatv`) that are harder to stub cleanly, so
this conftest focuses on the Roku surface. SSDP discovery parsing
is pure-Python and doesn't need any of this.
"""

from __future__ import annotations

import io
import sys
import types
from unittest.mock import MagicMock

import pytest


# --- clicker.const stub --------------------------------------------------

def _ensure_const_stub() -> None:
    if "clicker.const" in sys.modules:
        return
    try:
        import clicker.const  # noqa: F401
        return
    except Exception:
        pass
    m = types.ModuleType("clicker.const")
    m.APP_ID = "land.rob.clicker"
    m.APP_NAME = "Clicker"
    m.VERSION = "test"
    m.PKGDATADIR = ""
    m.LOCALEDIR = ""
    sys.modules["clicker.const"] = m


_ensure_const_stub()


# --- mock urlopen (shared shape with the banter harness) ----------------

class _FakeResp:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self.headers = {}

    def read(self, *args, **kwargs) -> bytes:
        return self._buf.read(*args, **kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self._buf.close()
        return False


class MockHTTP:
    """Captures urlopen calls and returns queued responses in order.
    Roku ECP is request/response with no retries on the clicker side,
    so the queue interface is simpler than banter's."""

    def __init__(self) -> None:
        self.calls: list = []
        self._responses: list = []

    def push_bytes(self, body: bytes, status: int = 200) -> None:
        self._responses.append(("ok", body, status))

    def push_error(self, exc: Exception) -> None:
        self._responses.append(("error", exc))

    def __call__(self, request, data=None, timeout=None):
        url = getattr(request, "full_url", None) or request.get_full_url()
        self.calls.append({
            "method": request.get_method(),
            "url": url,
            "headers": dict(request.headers),
            "body": data,
            "timeout": timeout,
        })
        if not self._responses:
            pytest.fail(
                f"MockHTTP got an unexpected request: {request.get_method()} {url}; "
                f"queue empty"
            )
        head, *rest = self._responses[0], *self._responses[1:]
        self._responses = rest
        if head[0] == "ok":
            return _FakeResp(head[1], head[2])
        raise head[1]


@pytest.fixture
def http(monkeypatch) -> MockHTTP:
    import clicker.devices.roku as roku_mod
    mock = MockHTTP()
    monkeypatch.setattr(roku_mod.urllib.request, "urlopen", mock)
    return mock
