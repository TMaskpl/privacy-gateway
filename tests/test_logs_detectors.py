import time

from privacy_gateway.detectors.logs import detect_logs
from privacy_gateway.stoplist import Dictionary, load_dictionary


def found(text, d=None):
    return {(s.category, s.text(text)) for s in detect_logs(text, d)}


def test_ipv4_masked_loopback_kept():
    f = found("z 10.254.0.1 do 192.168.1.5:8006 oraz 127.0.0.1 i 0.0.0.0, sieć 10.0.0.0/24")
    assert {("IP", "10.254.0.1"), ("IP", "192.168.1.5"), ("IP", "10.0.0.0")} <= f
    assert ("IP", "127.0.0.1") not in f and ("IP", "0.0.0.0") not in f


def test_ipv4_rejects_invalid_and_five_octets():
    assert not [c for c, _ in found("wersja 999.1.1.1 oraz 1.2.3.4.5") if c == "IP"]


def test_ipv6_valid_only():
    f = found("addr fe80::1c2d:3e4f:5a6b:7c8d i 2001:db8::ff00:42:8329 oraz czas 04:50:01 i std::vector i ::1")
    assert ("IPV6", "fe80::1c2d:3e4f:5a6b:7c8d") in f and ("IPV6", "2001:db8::ff00:42:8329") in f
    assert not [x for x in f if x[0] == "IPV6" and x[1] in ("04:50:01", "::1", "::")]


def test_mac_both_separators():
    assert {("MAC", "BC:24:11:76:64:33"), ("MAC", "bc-24-11-76-64-34")} <= found("DHCPACK BC:24:11:76:64:33 i bc-24-11-76-64-34 laptop")


def test_host_fqdn_and_syslog_field_and_dictionary():
    text = "Dec 24 06:00:11 srv-app01 sshd[5]: connect to db.firma.pl via srv-db01 ok\n2026-12-24T04:50:01+01:00 srv-app01 cron: x"
    f = found(text, Dictionary(frozenset(), frozenset({"srv-db01"}), frozenset()))
    assert {("HOST", "srv-app01"), ("HOST", "db.firma.pl"), ("HOST", "srv-db01"), ("HOST", "srv-app01")} <= f


def test_host_key_value_and_no_false_fqdn_for_files():
    f = found("hostname=lab7 plik config.yaml i service pve-ui.service")
    assert ("HOST", "lab7") in f
    assert not [x for x in f if x[1] in ("config.yaml", "pve-ui.service")]


def test_secrets_kv_json_bearer_jwt_url_creds_private_key():
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dBjftJeZ4CVPmB92K27uhbUJU1p1r"
    text = (f'password=Tajne123 "token": "abcd1234efgh" Authorization: Bearer abcdefghij0123456789 jwt {jwt} '
            "url postgres://admin:S3krEt@db.local/app key AKIAABCDEFGHIJKLMNOP "
            "-----BEGIN RSA PRIVATE KEY-----\nMIIB\nabc\n-----END RSA PRIVATE KEY-----")
    f = found(text)
    for v in ("Tajne123", "abcd1234efgh", "abcdefghij0123456789", jwt, "admin:S3krEt", "AKIAABCDEFGHIJKLMNOP"):
        assert ("SEKRET", v) in f, v
    assert any(c == "SEKRET" and v.startswith("-----BEGIN RSA PRIVATE KEY") for c, v in f)


def test_secret_masks_value_not_key():
    t = "password=Tajne123"
    s = [x for x in detect_logs(t) if x.category == "SEKRET"][0]
    assert s.text(t) == "Tajne123"


def test_login_patterns_and_system_users_kept():
    f = found("Failed password for invalid user admin from x; Accepted publickey for root from y; "
              "Failed password for jkowalski from z; session opened for user anowak; login: mnowak; user=pzajac")
    assert {("LOGIN", "jkowalski"), ("LOGIN", "anowak"), ("LOGIN", "mnowak"), ("LOGIN", "pzajac")} <= f
    assert not [x for x in f if x[1] in ("admin", "root")]


def test_dictionary_mask_words(tmp_path):
    y = tmp_path / "d.yaml"
    y.write_text("ignore: [Hermes]\nhosts: [srv-web]\nmask: [ProjektOrion]\n", encoding="utf-8")
    d = load_dictionary(y)
    assert d.ignore == {"Hermes"} and d.hosts == {"srv-web"} and d.mask == {"ProjektOrion"}
    assert ("NAZWA", "ProjektOrion") in found("zadanie ProjektOrion ruszyło", d)


def test_logs_detectors_linear_time():
    for text in ["a" * 100000, "token=" * 15000, "a.b." * 25000, "1." * 50000, ":" * 100000, "user " * 20000,
                 "-----BEGIN PRIVATE KEY-----" * 4000]:
        t0 = time.perf_counter()
        detect_logs(text)
        assert time.perf_counter() - t0 < 1.5, text[:20]


def test_proxmox_upid_node_and_http_host_header():
    text = "task UPID:pve-node1:0000A1:vzdump:101: ok\nHost: srv-db01\n"
    found = {(s.category, s.text(text)) for s in detect_logs(text)}
    assert ("HOST", "pve-node1") in found and ("HOST", "srv-db01") in found
