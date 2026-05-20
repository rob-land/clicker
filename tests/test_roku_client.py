"""Roku ECP — keypress dispatch, /query parsing, ping behaviour.

The ECP wire format is a forgiving HTTP API but a few quirks bite:

  * /keypress/Lit_<char> is the literal-character path, used for
    typing into search fields. The character must be URL-encoded
    (spaces → %20, special → %xx);
  * /query/device-info returns XML whose `is-tv` field gates the
    channel-up/down buttons in the UI;
  * ping() must never raise — it's called from the discovery code
    path and the result is just "did the host respond?".
"""
import urllib.parse
from urllib.error import URLError

import pytest

from clicker.devices.base import DeviceProtocol, StreamingDevice
from clicker.devices.roku import RokuClient


def _device(host: str = "192.0.2.10", port: int = 0) -> StreamingDevice:
    return StreamingDevice(
        name="Living Room", host=host, protocol=DeviceProtocol.ROKU, port=port,
    )


# --- URL construction -------------------------------------------------

def test_base_url_defaults_to_port_8060(http):
    """Roku ECP listens on 8060 unless the user has explicitly
    overridden the port. Default-port assumption is load-bearing
    for discovery → control."""
    http.push_bytes(b"")  # for the POST we're about to make
    RokuClient(_device("192.0.2.10"))._post("/keypress/Home")
    assert http.calls[0]["url"].startswith("http://192.0.2.10:8060/")


def test_explicit_port_overrides_default(http):
    http.push_bytes(b"")
    RokuClient(_device("192.0.2.10", port=9999))._post("/keypress/Home")
    assert http.calls[0]["url"].startswith("http://192.0.2.10:9999/")


# --- keypress dispatch -----------------------------------------------

def test_keypress_uses_keymap_for_named_actions(http):
    """Symbolic actions like `options` must map through KEYMAP to the
    ECP-specific name (`Info`). Regressing the mapping silently breaks
    a remote button that still *looks* like it's working."""
    http.push_bytes(b"")
    http.push_bytes(b"")
    http.push_bytes(b"")
    http.push_bytes(b"")

    client = RokuClient(_device())
    for action, ecp in [
        ("options", "Info"),
        ("play_pause", "Play"),
        ("instant_replay", "InstantReplay"),
        ("mute", "VolumeMute"),
    ]:
        http.calls.clear()
        client.keypress(action)
        assert http.calls[0]["url"].endswith(f"/keypress/{ecp}"), (
            f"{action} should map to {ecp!r}, got {http.calls[0]['url']}"
        )


def test_keypress_digit_uses_lit_path(http):
    """Digits (channel-tuning on TV models) go via the literal path."""
    http.push_bytes(b"")
    RokuClient(_device()).keypress("digit_3")
    assert http.calls[0]["url"].endswith("/keypress/Lit_3")


def test_keypress_text_url_encodes_each_character(http):
    """`text_hello world` sends one POST per character. Spaces and
    special characters URL-encode; the action prefix's own decode
    happens before the per-char loop, so `text_a%20b` types
    `a b` (three keypresses)."""
    for _ in range(3):
        http.push_bytes(b"")
    RokuClient(_device()).keypress("text_a%20b")
    urls = [c["url"] for c in http.calls]
    assert len(urls) == 3
    assert urls[0].endswith("/keypress/Lit_a")
    assert urls[1].endswith("/keypress/Lit_%20")
    assert urls[2].endswith("/keypress/Lit_b")


def test_keypress_unknown_action_does_nothing(http):
    """Unknown actions (typo, future key not yet mapped) silently
    no-op rather than crashing the remote page."""
    # No responses queued — if keypress made any request, MockHTTP fails.
    RokuClient(_device()).keypress("unknown-action-name")
    assert http.calls == []


def test_keypress_swallows_errors(http):
    """Network failure to a Roku must not bubble — the UI is a remote
    and the next button press should still work. Same intent as
    pyatv's swallow-and-log; clicker's Roku client does it explicitly."""
    http.push_error(URLError("dead host"))
    # No raise → test passes.
    RokuClient(_device()).keypress("home")


# --- /query/apps ----------------------------------------------------

def test_get_apps_parses_xml(http):
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<apps>'
        b'<app id="12" type="appl" version="1.2.3">Netflix</app>'
        b'<app id="2285" type="appl" version="3.0.0">Hulu</app>'
        b'<app id="13" type="appl" version="5.5.5">Amazon Prime</app>'
        b'</apps>'
    )
    http.push_bytes(xml)

    apps = RokuClient(_device()).get_apps()
    # Sorted by name (case-insensitive).
    assert [a.name for a in apps] == ["Amazon Prime", "Hulu", "Netflix"]
    netflix = next(a for a in apps if a.name == "Netflix")
    assert netflix.app_id == "12"
    assert netflix.version == "1.2.3"


def test_launch_app_posts_to_launch_id(http):
    http.push_bytes(b"")
    assert RokuClient(_device()).launch_app("12") is True
    assert http.calls[0]["method"] == "POST"
    assert http.calls[0]["url"].endswith("/launch/12")


def test_launch_app_returns_false_on_error(http):
    from urllib.error import URLError

    http.push_error(URLError("offline"))
    assert RokuClient(_device()).launch_app("12") is False


def test_supports_digit_actions(http):
    client = RokuClient(_device())
    assert client.supports("digit_0") is True
    assert client.supports("digit_9") is True
    assert client.supports("digit_x") is False


# --- /query/device-info --------------------------------------------

def test_get_device_info_flattens_xml_children_to_dict(http):
    xml = (
        b'<?xml version="1.0"?>'
        b'<device-info>'
        b'<model-name>Roku Streaming Stick+</model-name>'
        b'<serial-number>YK1234567890</serial-number>'
        b'<is-tv>false</is-tv>'
        b'<friendly-device-name>Living Room</friendly-device-name>'
        b'</device-info>'
    )
    http.push_bytes(xml)

    info = RokuClient(_device()).get_device_info()
    assert info["model-name"] == "Roku Streaming Stick+"
    assert info["serial-number"] == "YK1234567890"
    assert info["is-tv"] == "false"
    assert info["friendly-device-name"] == "Living Room"


def test_get_device_info_returns_empty_on_parse_failure(http):
    """A unit returning HTML or garbage on /query/device-info shouldn't
    crash discovery — return {} so the caller falls back to host name."""
    http.push_bytes(b"<not even xml")
    info = RokuClient(_device()).get_device_info()
    assert info == {}


# --- is-tv gating --------------------------------------------------

def test_fetch_is_tv_true_enables_channel_buttons(http):
    """Channel ± should appear in the UI for TVs, hide for sticks.
    `fetch_is_tv` is the seam; we cache after the first call."""
    http.push_bytes(
        b'<device-info><is-tv>true</is-tv></device-info>'
    )
    client = RokuClient(_device())
    assert client.fetch_is_tv() is True
    assert client.supports("channel_up") is True
    # Second call must not re-query — would fail MockHTTP (empty queue).
    assert client.fetch_is_tv() is True


def test_fetch_is_tv_false_hides_channel_buttons(http):
    http.push_bytes(
        b'<device-info><is-tv>false</is-tv></device-info>'
    )
    client = RokuClient(_device())
    assert client.fetch_is_tv() is False
    assert client.supports("channel_up") is False
    assert client.supports("channel_down") is False


def test_supports_text_and_apps_always_true(http):
    """text input + apps list are universally supported on Roku
    (sticks and TVs both)."""
    client = RokuClient(_device())
    assert client.supports("text") is True
    assert client.supports("apps") is True


# --- ping ----------------------------------------------------------

def test_ping_returns_true_on_2xx(http):
    http.push_bytes(b'<device-info/>')
    assert RokuClient(_device()).ping() is True


def test_ping_returns_false_on_network_error(http):
    """ping() is called from the discovery enrich + the
    online-indicator hover — must never raise."""
    http.push_error(URLError("host unreachable"))
    assert RokuClient(_device()).ping() is False
