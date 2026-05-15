"""SSDP discovery — `_parse_location` reads M-SEARCH responses.

The multicast send/receive needs an actual socket so we skip the
network path; but the response parser is pure-Python and trivially
testable. Regressing the LOCATION header parse silently breaks
discovery — devices show up in mDNS but Roku-via-SSDP doesn't.
"""
import pytest

from clicker.discovery.ssdp import _parse_location


def _ssdp_response(*headers: str) -> bytes:
    return ("HTTP/1.1 200 OK\r\n" + "\r\n".join(headers) + "\r\n\r\n").encode("utf-8")


def test_extracts_location_url():
    raw = _ssdp_response(
        "Cache-Control: max-age=3600",
        "ST: roku:ecp",
        "Location: http://192.0.2.10:8060/",
        "USN: uuid:roku:ecp:YK1234567890",
    )
    assert _parse_location(raw) == "http://192.0.2.10:8060/"


def test_returns_none_when_location_absent():
    raw = _ssdp_response(
        "Cache-Control: max-age=3600",
        "ST: roku:ecp",
        "USN: uuid:roku:ecp:YK1234567890",
    )
    assert _parse_location(raw) is None


def test_case_insensitive_header_name():
    """SSDP header names are case-insensitive per RFC 7230. Roku
    devices in the wild send `Location:` (capital L) but a misbehaving
    repeater or proxy might lowercase it."""
    raw = _ssdp_response("location: http://10.0.0.5:8060/")
    assert _parse_location(raw) == "http://10.0.0.5:8060/"


def test_trims_surrounding_whitespace():
    raw = _ssdp_response("Location:    http://10.0.0.5:8060/   ")
    assert _parse_location(raw) == "http://10.0.0.5:8060/"


def test_handles_non_utf8_garbage():
    """We decode with `errors='ignore'` — even a truly malformed
    response should parse what's parseable, not crash."""
    raw = b"HTTP/1.1 200 OK\r\nLocation: http://10.0.0.5:8060/\r\n\xff\xfeJunk\r\n\r\n"
    assert _parse_location(raw) == "http://10.0.0.5:8060/"


def test_first_location_wins_when_duplicated():
    """A device repeating LOCATION (unlikely but legal) should
    resolve to the first one — same as how real SSDP clients
    handle duplicates."""
    raw = _ssdp_response(
        "Location: http://10.0.0.5:8060/",
        "Location: http://10.0.0.99:8060/",
    )
    assert _parse_location(raw) == "http://10.0.0.5:8060/"
