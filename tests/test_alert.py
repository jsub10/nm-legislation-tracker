"""Telling the Mac's owner about failed updates. No mail server, Keychain or outside service: all are passed in or replaced."""
import datetime as dt
import io
import json
import urllib.request

import pytest

from nmleg import __main__ as cli, alert, engine, fetch
from nmleg.times import MT

NOW = dt.datetime(2027, 1, 4, 6, 1, tzinfo=MT)
URL = "https://hc-ping.com/abc"


def report(tmp_path, ok, conf=None, mail_ok=True, ping_ok=True, word="secret", output="mail         failed: x", test=False):
    """-> (result of report_update, emails sent, check-ins made)"""
    a, m = tmp_path / "alerts.json", tmp_path / "mail.json"
    a.write_text(json.dumps(conf or {"to": "mac@example.org", "check_in": URL}))
    m.write_text(json.dumps({"to": "owner@example.org", "from": "tracker@example.com"}))
    sent, pings = [], []
    result = engine.report_update(
        ok, output, NOW, a, m, test,
        send=lambda msg, *k: (sent.append(msg), (True, "sent") if mail_ok else (None, "failed: refused"))[1],
        secret=lambda account: (word, "read") if word else (None, "failed: no Keychain entry"),
        check_in=lambda url, good: (pings.append((url, good)), (True, "checked in") if ping_ok else (None, "failed: timed out"))[1])
    return result, sent, pings


def test_a_good_update_only_checks_in(tmp_path):
    assert report(tmp_path, True) == ((True, ["checked in"]), [], [(URL, True)])


def test_a_failed_update_emails_the_macs_owner_and_no_one_else(tmp_path):
    (good, said), sent, pings = report(tmp_path, False)
    assert good and pings == [(URL, False)] and said[0] == "email sent to mac@example.org"
    assert sent[0]["To"] == "mac@example.org" and "6:01 AM update had a problem" in sent[0]["Subject"]
    assert "mail         failed: x" in sent[0].get_content()


@pytest.mark.parametrize("broken", [{"mail_ok": False}, {"word": None}])
def test_when_the_alert_email_fails_the_check_in_says_failed(tmp_path, broken):
    (good, said), _, pings = report(tmp_path, True, test=True, **broken)
    assert not good and pings == [(URL, False)] and said[0].startswith("email failed")


def test_a_check_in_that_fails_or_is_not_set_up_is_said(tmp_path):
    (good, said), *_ = report(tmp_path, True, ping_ok=False)
    assert not good and said == ["check-in failed: timed out"]
    (good, said), _, pings = report(tmp_path, True, conf={"to": "mac@example.org"})
    assert good and pings == [] and "nobody is told if an update never runs" in said[0]


def test_missing_or_wrong_settings_fail_plainly(tmp_path):
    good, said = engine.report_update(True, "", NOW, tmp_path / "none.json", tmp_path / "mail.json")
    assert not good and "no alert settings" in said[0]
    assert not report(tmp_path, True, conf={"to": "a@b.org", "check_in": "hc-ping.com/abc"})[0][0]


def crash():
    print("bill database read")
    raise RuntimeError("boom")


def stop():
    raise SystemExit("No master list at x")


@pytest.mark.parametrize("job, ok, says", [
    (lambda: 0, True, ""), (lambda: None, True, ""), (lambda: 1, False, ""),
    (crash, False, "RuntimeError: boom"), (stop, False, "No master list at x")])
def test_every_way_an_update_can_end_is_reported(monkeypatch, capsys, job, ok, says):
    seen = []
    monkeypatch.setattr(engine, "report_update", lambda good, output, *a: (seen.append((good, output)), (True, ["checked in"]))[1])
    assert cli.watched(job, NOW) == (0 if ok else 1)
    assert seen[0][0] is ok and says in seen[0][1] and says in capsys.readouterr().out


def test_unread_sources_count_but_committee_pages_do_not():
    s = [{"name": "committee pages", "status": "failed: x"}, {"name": "bill database", "status": "failed: HTTP 503"}, {"name": "h.pdf", "status": "not posted"}]
    assert alert.unread(s) == ["bill database: failed: HTTP 503"]


@pytest.mark.parametrize("answer, ok", [(b"OK", True), (b"OK (not found)", False), (b"OK (rate limited)", False)])
def test_only_a_plain_ok_counts_as_a_check_in(monkeypatch, answer, ok):
    """healthchecks.io answers 200 even when the address belongs to no check."""
    asked = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda r, timeout: (asked.append(r.full_url), io.BytesIO(answer))[1])
    assert bool(fetch.check_in(URL, True)[0]) is ok and fetch.check_in(URL, False)
    assert asked == [URL, URL + "/fail"]
