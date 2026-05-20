"""Android TV per-host pairing list (GSettings JSON helpers)."""

from clicker.devices.android_tv import paired_hosts_from_json, paired_hosts_to_json


def test_paired_hosts_from_json_empty():
    assert paired_hosts_from_json('') == set()
    assert paired_hosts_from_json('[]') == set()


def test_paired_hosts_from_json_ignores_garbage():
    assert paired_hosts_from_json('not json') == set()
    assert paired_hosts_from_json('[1, null]') == set()


def test_paired_hosts_roundtrip():
    hosts = {'192.168.1.10', '10.0.0.5'}
    raw = paired_hosts_to_json(hosts)
    assert paired_hosts_from_json(raw) == hosts
    assert raw == '["10.0.0.5", "192.168.1.10"]'
