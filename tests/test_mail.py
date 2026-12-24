"""The email that takes each draft to the editor. No mail server and no Keychain: both are passed in."""
import datetime as dt
import json
import types

import pytest

from common import reference
from nmleg import engine, mail, store
from nmleg.times import MT

NOW = dt.datetime(2027, 2, 10, 19, 5, tzinfo=MT)
CONF = {"to": ["editor@example.org"], "from": "tracker@example.com"}
SOURCES = [{"name": "bill database", "status": "updated"},
           {"name": "hSched021127.pdf", "status": "failed: timed out", "warnings": ["page 2: a bill with no time"]}]


def prepare(tmp_path, conf=CONF):
    """A store after one update, an output folder from publish, and mail.json. -> (db, bulletin path, settings path)"""
    db = store.connect(tmp_path / "s.sqlite")
    store.save(db, NOW.isoformat(), SOURCES, {}, [], [], 2027, {})
    store.put(db, "news_status", {"Albuquerque Journal": "failed: HTTP 503", "Source New Mexico": "read"})
    entry = {"bill": "HB1", "recommendation": "support", "short_title": "", "bill_manager": "", "what_it_does": "d",
             "why": ["w"], "talking_points": ["t"], "links": []}
    _, paths, _ = engine.publish(db, reference(NOW.date()), NOW, tmp_path / "out", {"HB1": entry})
    settings = tmp_path / "mail.json"
    if conf is not None:
        settings.write_text(json.dumps(conf))
    return db, paths[0], settings


def keychain(word="secret"):
    return lambda account: (word, "read") if word else (None, "failed: no Keychain entry")


def test_the_draft_goes_to_the_editor_with_three_files_and_every_problem(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    sent = []
    state = engine.send_draft(db, NOW, bulletin, settings, send=lambda *a: (sent.append(a), (True, "sent"))[1], secret=keychain())
    assert state == "sent to editor@example.org"
    msg, host, port, user, word = sent[0]
    assert (host, port, user, word) == ("smtp.gmail.com", 465, "tracker@example.com", "secret")
    assert msg["To"] == "editor@example.org"
    assert msg["Subject"].startswith("Draft for review: February 10, 2027.")
    assert [p.get_filename() for p in msg.iter_attachments()] == [bulletin.name, "master-list.md", "editors-to-do.md"]
    text = msg.get_body(("plain",)).get_content()
    assert "Nothing has been posted" in text and "forward" in text
    assert "Written February 10, 2027 at 7:05 PM" in text
    # A failed download or outlet is named, so it never looks like a quiet day.
    assert "hSched021127.pdf: failed: timed out" in text and "Albuquerque Journal: failed: HTTP 503" in text
    assert "Every source was read" not in text and "page 2: a bill with no time" in text


def test_a_clean_run_says_every_source_was_read(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    store.save(db, NOW.isoformat(), [{"name": "bill database", "status": "unchanged"}], {}, [], [], 2027, {})
    store.put(db, "news_status", {})
    msg = mail.message(mail.settings(settings), bulletin, store.last_sources(db), {}, NOW)
    assert "Every source was read." in msg.get_body(("plain",)).get_content()


@pytest.mark.parametrize("conf, reason", [(None, "no mail settings"), ({"from": "a@b.c"}, "needs \"to\""),
                                          ({"to": "e@x.org"}, "needs \"to\"")])
def test_missing_settings_are_reported_and_nothing_is_sent(tmp_path, conf, reason):
    db, bulletin, settings = prepare(tmp_path, conf)
    state = engine.send_draft(db, NOW, bulletin, settings, send=pytest.fail, secret=keychain())
    assert state.startswith("failed") and reason in state


def test_a_missing_password_or_refused_login_is_reported(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    assert engine.send_draft(db, NOW, bulletin, settings, send=pytest.fail, secret=keychain(None)).startswith("failed: no Keychain")
    refused = lambda *a: (None, "failed: the mail server refused the account or app password")
    assert "refused" in engine.send_draft(db, NOW, bulletin, settings, send=refused, secret=keychain())


def test_settings_accept_one_address_and_fill_in_gmail():
    path = types.SimpleNamespace(exists=lambda: True, name="mail.json",
                                 read_text=lambda _: json.dumps({"_about": "x", "to": "e@x.org", "from": "t@gmail.com"}))
    assert mail.settings(path) == {"to": ["e@x.org"], "from": "t@gmail.com", "host": "smtp.gmail.com", "port": 465}


def test_the_newest_bulletin_is_the_one_sent_by_hand(tmp_path):
    assert mail.latest(tmp_path) is None
    for name in ("bulletin-2027-02-09-1900.md", "bulletin-2027-02-10-0600.md", "master-list.md"):
        (tmp_path / name).write_text("# x\n")
    assert mail.latest(tmp_path).name == "bulletin-2027-02-10-0600.md"


def test_the_password_comes_from_the_keychain_entry():
    calls = []
    run = lambda cmd, **k: (calls.append(cmd), types.SimpleNamespace(returncode=0, stdout="pw\n"))[1]
    assert mail.password("t@gmail.com", run) == ("pw", "read")
    assert calls[0] == ["security", "find-generic-password", "-s", "new-mexico-legislative-tracker-mail", "-a", "t@gmail.com", "-w"]
    missing = lambda cmd, **k: types.SimpleNamespace(returncode=44, stdout="")
    assert mail.password("t@gmail.com", missing)[0] is None
