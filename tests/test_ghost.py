"""The bulletin as an email-only Ghost newsletter. No Ghost site and no Keychain: a fake Ghost is passed in."""
import base64
import datetime as dt
import hashlib
import hmac
import json
import types
import urllib.parse

import pytest

from nmleg import engine, ghost, mail, store
from nmleg.times import MT

KEY = "6489f1a2b3c4d5e6f7a8b9c0:" + "ab" * 32
SITE = "https://example.ghost.io"
CLOCK = lambda: dt.datetime(2027, 2, 10, 5, 0, tzinfo=dt.timezone.utc)
BULLETIN = "# February 10, 2027. Two Bills Need Action\n\nAs of Wed Feb 10, 6:00 AM.\n\n| Bill | Act by |\n|---|---|\n| HB 1 \\*x\\* | 8:00 AM |\n"


SUBMITTED = {"status": "submitted"}


def fake_ghost(fail=None, email=SUBMITTED, status_after=None, later=()):
    """A Ghost that keeps its posts in memory. fail: {(method, n-th call of that method): status}. email: the email as the
    send's answer shows it; later: what each following read shows, as real Ghost settles the email a moment after answering.
    -> (request function, log, posts)"""
    posts, log, count, later = {}, [], {}, list(later)

    def request(method, url, token, version, body=None):
        count[method] = count.get(method, 0) + 1
        log.append((method, url, body))
        assert url.startswith(f"{SITE}/ghost/api/admin/posts/") and version == "v6.0" and token.count(".") == 2
        if (method, count[method]) in (fail or {}):
            return None, fail[(method, count[method])]
        path, _, query = url.removeprefix(f"{SITE}/ghost/api/admin/").partition("?")
        if method == "POST":
            p = {**body["posts"][0], "id": f"p{len(posts) + 1}", "updated_at": "2027-02-10T05:00:00.000Z"}
            posts[p["id"]] = p
            return {"posts": [p]}, "ok"
        pid = path.split("/")[1]
        if pid not in posts:
            return None, "failed: HTTP 404: Post not found."
        if method == "GET" and later and posts[pid].get("query"):
            posts[pid]["email"] = later.pop(0)
        if method == "PUT":
            change = body["posts"][0]
            assert change["updated_at"] == posts[pid]["updated_at"]
            sent = "sent" if change["email_only"] and change["status"] == "published" else change["status"]
            posts[pid].update(change, status=status_after or sent, query=urllib.parse.parse_qs(query), email=email)
        return {"posts": [posts[pid]]}, "ok"

    return request, log, posts


def prepare(tmp_path, mode="send", **conf):
    db = store.connect(tmp_path / "s.sqlite")
    bulletin = tmp_path / "bulletin-2027-02-10-0600.md"
    bulletin.write_text(BULLETIN)
    settings = tmp_path / "ghost.json"
    settings.write_text(json.dumps({"_about": "x", "site": SITE + "/", "newsletter": "action-alerts", "mode": mode, **conf}))
    return db, bulletin, settings


def keychain(word=KEY):
    return lambda site: (word, "read") if word else (None, "failed: no Admin API key")


def run(db, bulletin, settings, request, mode=None, when=None, secret=keychain(), waits=None):
    return engine.send_newsletter(db, bulletin, settings, mode, when, request=request, secret=secret, clock=CLOCK,
                                  wait=(waits.append if waits is not None else lambda s: None))


def test_the_token_is_signed_with_the_secret_and_lasts_five_minutes():
    t = ghost.token(KEY, CLOCK())
    head, body, sig = t.split(".")
    unpad = lambda s: json.loads(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))
    assert unpad(head) == {"alg": "HS256", "kid": "6489f1a2b3c4d5e6f7a8b9c0", "typ": "JWT"}
    iat = int(CLOCK().timestamp())
    assert unpad(body) == {"iat": iat, "exp": iat + 300, "aud": "/admin/"}
    good = hmac.new(bytes.fromhex("ab" * 32), f"{head}.{body}".encode(), hashlib.sha256).digest()
    assert base64.urlsafe_b64decode(sig + "=" * (-len(sig) % 4)) == good


def test_the_heading_becomes_the_title_and_the_rest_one_markdown_card_unchanged():
    post = ghost.draft(BULLETIN)["posts"][0]
    assert post["title"] == "February 10, 2027. Two Bills Need Action" and post["status"] == "draft"
    assert post["email_only"] is True                    # a draft finished by hand in Ghost stays off the site
    root = json.loads(post["lexical"])["root"]
    assert root["type"] == "root" and len(root["children"]) == 1
    card = root["children"][0]
    assert card["type"] == "markdown"
    # Escapes and table pipes pass through untouched: the card renders exactly what was checked in the Markdown preview.
    assert card["markdown"] == BULLETIN.split("\n\n", 1)[1]


def test_the_web_copy_gets_a_style_for_the_bill_titles_outside_the_text():
    post = ghost.draft(BULLETIN)["posts"][0]
    assert post["codeinjection_head"] == ghost.WEB_STYLE and "#098E5B" in ghost.WEB_STYLE and "<style" not in post["lexical"]


def test_each_divider_becomes_a_yellow_line_of_its_own_in_the_email():
    text = "# T\n\nTop\n\n| a |\n|---|\n| b |\n\n### One\n\nx\n\n---\n\n### Two\n\ny\n\n---\n"
    blocks = json.loads(ghost.draft(text)["posts"][0]["lexical"])["root"]["children"]
    assert [b["type"] for b in blocks] == ["markdown", "html", "markdown", "html"]
    assert blocks[1]["html"] == blocks[3]["html"] == ghost.LINE and "2px solid #f9c430" in ghost.LINE
    assert ghost.LINE.count("display: table; width: 100%;") == 2 and "{" not in ghost.LINE      # or the site's theme hides it
    assert "padding: 6px 0 0;" in ghost.LINE                # no space added below the line
    assert blocks[0]["markdown"].startswith("Top\n\n| a |\n|---|") and blocks[2]["markdown"] == "### Two\n\ny\n"


def test_sending_makes_a_draft_then_releases_it_by_email_only(tmp_path):
    db, bulletin, settings = prepare(tmp_path, segment="status:free")
    request, log, posts = fake_ghost(email={"status": "pending", "email_count": 212},
                                     later=[{"status": "submitting"}, {"status": "submitted", "email_count": 212}])
    waits = []
    assert run(db, bulletin, settings, request, waits=waits) == "sent to 212 subscribers"
    # Ghost answers before the email goes, so the tracker asks again until it has been handed to the email service.
    assert [m for m, _, _ in log] == ["POST", "PUT", "GET", "GET"] and waits == [3, 3]
    p = posts["p1"]
    assert p["email_only"] is True and p["status"] == "sent"
    assert p["query"] == {"newsletter": ["action-alerts"], "email_segment": ["status:free"]}
    assert store.load(db, "ghost", {})[bulletin.name]["state"] == "sent to 212 subscribers"


def test_a_scheduled_send_carries_the_time_in_utc(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost()
    when = ghost.at("06:00", dt.datetime(2027, 2, 9, 23, 0, tzinfo=MT))
    assert when == dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT)
    assert run(db, bulletin, settings, request, when=when) == "scheduled for 2027-02-10T13:00:00.000Z"
    assert posts["p1"]["status"] == "scheduled" and posts["p1"]["email_only"] is True


def test_the_schedule_time_is_today_if_still_ahead_else_tomorrow():
    assert ghost.at("06:00", dt.datetime(2027, 2, 10, 5, 59, tzinfo=MT)) == dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT)
    assert ghost.at("06:00", dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT)) == dt.datetime(2027, 2, 11, 6, 0, tzinfo=MT)
    with pytest.raises(ValueError):
        ghost.at("six", dt.datetime(2027, 2, 10, tzinfo=MT))


def test_draft_mode_stops_at_a_draft_and_gives_the_editor_link(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="draft")
    request, log, posts = fake_ghost()
    state = run(db, bulletin, settings, request)
    assert state.startswith(f"draft ready in Ghost: {SITE}/ghost/#/editor/post/p1 . ")
    # Ghost's Publish screen ignores email_only on a draft, so the person finishing it is told to choose Email only.
    assert "Email only, not Publish and email" in state
    # A draft cannot hold its newsletter: Ghost starts on the site's default one, so the person is told which to choose.
    assert "the newsletter “action-alerts”, since" in state
    assert [m for m, _, _ in log] == ["POST"] and posts["p1"]["status"] == "draft"
    # Asked again, it finds the same draft instead of making a second one.
    assert run(db, bulletin, settings, request).startswith("draft already in Ghost")
    assert len(posts) == 1


def test_the_editor_is_told_the_newsletters_name_as_ghost_shows_it(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="draft", newsletter_name="Action items")
    assert "the newsletter “Action items”, since" in run(db, bulletin, settings, fake_ghost()[0])


def test_the_command_line_toggles_the_mode_for_one_run(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="send")
    request, log, posts = fake_ghost()
    assert run(db, bulletin, settings, request, mode="draft").startswith("draft ready")
    # Later the same draft is sent, not a copy of it.
    assert run(db, bulletin, settings, request, mode="send") == "sent"
    assert len(posts) == 1 and [m for m, _, _ in log] == ["POST", "GET", "PUT"]


def test_a_bulletin_is_never_sent_twice(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost()
    assert run(db, bulletin, settings, request) == "sent"
    again = run(db, bulletin, settings, request)
    assert again.startswith("not sent: this bulletin's newsletter is already sent in Ghost (sent)")
    assert [m for m, _, _ in log] == ["POST", "PUT", "GET"]


def test_a_draft_sent_by_hand_in_ghost_is_not_sent_again(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="draft")
    request, log, posts = fake_ghost()
    run(db, bulletin, settings, request)
    posts["p1"]["status"] = "sent"                       # the editor sent it from Ghost's editor
    assert run(db, bulletin, settings, request, mode="send").startswith("not sent: this bulletin's newsletter is already sent")


def test_a_send_whose_answer_was_lost_is_checked_before_trying_again(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(fail={("PUT", 1): "failed: timed out"})
    first = run(db, bulletin, settings, request)
    assert first.startswith("failed: timed out; the draft stays in Ghost")
    posts["p1"]["status"] = "sent"                       # it went after all
    assert run(db, bulletin, settings, request).startswith("not sent")
    assert len(posts) == 1


def test_a_refused_send_leaves_the_draft_and_a_retry_uses_it(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(fail={("PUT", 1): "failed: HTTP 422: Newsletter not found"})
    assert "Newsletter not found" in run(db, bulletin, settings, request)
    assert run(db, bulletin, settings, request) == "sent" and len(posts) == 1


def test_a_sent_newsletter_deleted_from_ghost_is_not_sent_again_without_resend(tmp_path):
    """Seen December 25: a post deleted in Ghost was made and sent again. After a real send that would reach everyone twice."""
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost()
    assert run(db, bulletin, settings, request) == "sent"
    posts.clear()                                        # someone tidied Ghost
    state = run(db, bulletin, settings, request)
    assert state.startswith("not sent: this bulletin's newsletter was deleted from Ghost after it was 'sent'") and "--resend" in state
    assert [m for m, _, _ in log].count("PUT") == 1
    assert engine.send_newsletter(db, bulletin, settings, None, None, request=request, secret=keychain(), clock=CLOCK,
                                  wait=lambda s: None, resend=True) == "sent"


def test_a_post_deleted_in_ghost_is_made_again(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="draft")
    request, log, posts = fake_ghost()
    run(db, bulletin, settings, request)
    posts.clear()
    assert run(db, bulletin, settings, request).startswith("draft ready")


def test_when_ghost_cannot_be_asked_nothing_is_sent(tmp_path):
    db, bulletin, settings = prepare(tmp_path, mode="draft")
    request, log, posts = fake_ghost(fail={("GET", 1): "failed: HTTP 503"})
    run(db, bulletin, settings, request)
    state = run(db, bulletin, settings, request, mode="send")
    assert state.startswith("failed: cannot check") and "nothing was sent" in state
    assert [m for m, _, _ in log] == ["POST", "GET"]


@pytest.mark.parametrize("email, status, said", [({"status": "failed", "error": "Email service is unavailable"}, None,
                                                  "failed: Ghost could not send the email (Email service is unavailable)"),
                                                 (SUBMITTED, "draft", "failed: Ghost left the newsletter as draft")])
def test_a_send_ghost_did_not_carry_out_is_reported(tmp_path, email, status, said):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email=email, status_after=status)
    assert run(db, bulletin, settings, request).startswith(said)


def test_a_refused_key_or_unknown_site_is_reported(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(fail={("POST", 1): "failed: HTTP 401: Unknown Admin API Key"})
    assert run(db, bulletin, settings, request) == "failed: HTTP 401: Unknown Admin API Key"
    assert store.load(db, "ghost", {}) == {}
    assert run(db, bulletin, settings, pytest.fail, secret=keychain(None)) == "failed: no Admin API key"


@pytest.mark.parametrize("conf, reason", [(None, "no Ghost settings"), ({"site": "http://x.org", "newsletter": "n"}, "https://"),
                                          ({"site": "http://localhost.evil.org", "newsletter": "n"}, "https://"),
                                          ({"site": SITE}, "\"newsletter\""),
                                          ({"site": SITE, "newsletter": "n", "mode": "auto"}, "\"mode\" must be")])
def test_bad_settings_are_reported_and_nothing_is_sent(tmp_path, conf, reason):
    db, bulletin, settings = prepare(tmp_path)
    settings.unlink() if conf is None else settings.write_text(json.dumps(conf))
    state = run(db, bulletin, settings, pytest.fail)
    assert state.startswith("failed") and reason in state


def test_settings_fill_in_defaults_and_drop_the_trailing_slash():
    path = types.SimpleNamespace(exists=lambda: True, name="ghost.json",
                                 read_text=lambda _: json.dumps({"site": SITE + "/", "newsletter": "action-alerts"}))
    assert ghost.settings(path) == {"site": SITE, "newsletter": "action-alerts", "newsletter_name": "action-alerts", "author": None, "segment": "all",
                                    "mode": "draft", "version": "v6.0",
                                    "master_page": True}


def test_the_key_comes_from_the_keychain_entry_for_the_site():
    calls = []
    found = lambda cmd, **k: (calls.append(cmd), types.SimpleNamespace(returncode=0, stdout=KEY + "\n"))[1]
    assert ghost.key(SITE, found) == (KEY, "read")
    assert calls[0] == ["security", "find-generic-password", "-s", "new-mexico-legislative-tracker-ghost", "-a", SITE, "-w"]
    for out in ("", "not-a-key"):
        assert ghost.key(SITE, lambda cmd, **k: types.SimpleNamespace(returncode=0, stdout=out))[0] is None


def test_the_editors_email_says_when_the_newsletter_has_gone(tmp_path):
    bulletin = tmp_path / "bulletin-2027-02-10-0600.md"
    bulletin.write_text(BULLETIN)
    conf = {"to": ["editor@example.org"], "from": "t@example.com"}
    now = dt.datetime(2027, 2, 10, 6, 5, tzinfo=MT)
    text = lambda s: mail.message(conf, bulletin, [], {}, now, s).get_body(("plain",)).get_content()
    assert "has gone to subscribers" in text("sent to 212 subscribers") and "Ghost newsletter: sent to 212" in text("sent to 212 subscribers")
    drafted = text("draft ready in Ghost: https://x/ghost/#/editor/post/p1 . To send it, choose Publish, then Email only")
    assert "Nothing has gone to subscribers" in drafted and "Publishing it is the approval" in drafted and "editor/post/p1" in drafted
    assert "Ghost newsletter" not in text(None)


def test_an_answer_that_is_not_the_new_draft_stops_everything(tmp_path):
    """A redirected POST once came back as a list of old posts; publishing the first would email an old post to everyone."""
    db, bulletin, settings = prepare(tmp_path)
    log = []
    def request(method, url, token, version, body=None):
        log.append(method)
        return {"posts": [{"id": "old", "title": "Last spring's post", "status": "published", "updated_at": "x"}]}, "ok"
    assert run(db, bulletin, settings, request) == "failed: Ghost did not answer with the new draft; nothing was sent"
    assert log == ["POST"] and store.load(db, "ghost", {}) == {}


def test_a_redirect_is_reported_not_followed(tmp_path):
    import http.server, threading
    from nmleg import fetch
    seen = []
    class Moved(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(self.command)
            self.send_response(302); self.send_header("Location", "https://example.ghost.io/ghost/api/admin/posts/"); self.end_headers()
        do_GET = do_POST
        def log_message(self, *a): pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Moved)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        got, state = fetch.ghost("POST", f"http://127.0.0.1:{server.server_port}/ghost/api/admin/posts/", "t", "v6.0", {"posts": [{}]})
    finally:
        server.shutdown()
    assert got is None and "https://example.ghost.io/ghost/api/admin/posts/" in state and seen == ["POST"]


@pytest.mark.parametrize("site", ["http://localhost:2368", "http://127.0.0.1:2368/", "http://localhost"])
def test_a_ghost_on_this_mac_may_use_plain_http(site):
    path = types.SimpleNamespace(exists=lambda: True, name="ghost.json", read_text=lambda _: json.dumps({"site": site, "newsletter": "n"}))
    assert ghost.settings(path)["site"] == site.rstrip("/")


def test_an_email_that_fails_after_ghost_accepted_it_is_reported_as_failed(tmp_path):
    """Seen on a Ghost with no email service, December 25: the send's answer said sent, and the email failed a second later."""
    db, bulletin, settings = prepare(tmp_path)
    error = "An unexpected error occurred, please retry sending your newsletter."
    request, log, posts = fake_ghost(email={"status": "pending", "email_count": 2}, later=[{"status": "failed", "error": error}])
    state = run(db, bulletin, settings, request)
    assert state.startswith(f"failed: Ghost could not send the email ({error}); see {SITE}/ghost/#/editor/post/p1")
    assert store.load(db, "ghost", {})[bulletin.name]["state"].startswith("failed")
    # Asked again, it does not resend to everyone: it says the earlier send failed and where to retry it in Ghost.
    again = run(db, bulletin, settings, request)
    assert again.startswith("not sent again: this bulletin's newsletter is marked sent in Ghost, but Ghost could not send the email")
    assert "send it again from the post in Ghost" in again and [m for m, _, _ in log].count("PUT") == 1


def test_an_email_still_waiting_after_the_checks_is_not_called_sent(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email={"status": "pending"}, later=[{"status": "pending"}] * 20)
    waits = []
    state = engine.send_newsletter(db, bulletin, settings, None, None, request=request, secret=keychain(), clock=CLOCK,
                                   wait=waits.append, tries=4)
    assert state.startswith("not confirmed: Ghost accepted the newsletter, but its email is still pending; see ")
    assert waits == [3] * 4


def test_a_scheduled_send_is_not_waited_on(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email=None)
    waits = []
    when = dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT)
    assert run(db, bulletin, settings, request, when=when, waits=waits).startswith("scheduled for")
    assert waits == [] and [m for m, _, _ in log] == ["POST", "PUT"]


def test_a_newsletter_still_scheduled_after_its_time_has_failed():
    """Seen December 25: Ghost's scheduler fired, the send crashed, and the post stayed "scheduled" with no error."""
    post = {"status": "scheduled", "published_at": "2027-02-10T13:00:00.000Z"}
    at = lambda h, m: dt.datetime(2027, 2, 10, h, m, tzinfo=dt.timezone.utc)
    assert ghost.outcome(post, at(12, 0)) == "scheduled for 2027-02-10T13:00:00.000Z"
    assert ghost.outcome(post, at(13, 4)).startswith("scheduled")             # a few minutes' grace
    assert ghost.outcome(post, at(13, 6)) == "failed: Ghost did not send the newsletter at its scheduled time, 2027-02-10T13:00:00.000Z"
    assert ghost.outcome(post).startswith("scheduled")                         # no clock, no judgement


def test_the_check_finds_a_missed_scheduled_send_and_remembers_it(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email=None)
    run(db, bulletin, settings, request, when=dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT))       # 13:00 UTC
    late = lambda: dt.datetime(2027, 2, 10, 13, 10, tzinfo=dt.timezone.utc)
    early = lambda: dt.datetime(2027, 2, 10, 12, 0, tzinfo=dt.timezone.utc)
    assert engine.check_newsletters(db, settings, request, keychain(), early) == [(bulletin.name, "scheduled for 2027-02-10T13:00:00.000Z")]
    found = engine.check_newsletters(db, settings, request, keychain(), late)
    assert found[0][1].startswith("failed: Ghost did not send the newsletter at its scheduled time") and "/editor/post/p1" in found[0][1]
    # Reported once: a failure is settled, so the next check has nothing to ask.
    assert engine.check_newsletters(db, settings, pytest.fail, keychain(), late) == []


def test_the_check_records_a_scheduled_send_that_went(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email=None)
    run(db, bulletin, settings, request, when=dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT))
    posts["p1"].update(status="sent", email={"status": "submitted", "email_count": 212})
    assert engine.check_newsletters(db, settings, request, keychain(), CLOCK) == [(bulletin.name, "sent to 212 subscribers")]
    assert store.load(db, "ghost", {})[bulletin.name]["state"] == "sent to 212 subscribers"


def test_the_check_reports_a_deleted_post_and_an_unreachable_ghost(tmp_path):
    db, bulletin, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(email=None)
    run(db, bulletin, settings, request, when=dt.datetime(2027, 2, 10, 6, 0, tzinfo=MT))
    down, _, _ = fake_ghost(fail={("GET", 1): "failed: HTTP 503"})
    assert engine.check_newsletters(db, settings, down, keychain(), CLOCK)[0][1].startswith("cannot check: failed: HTTP 503")
    assert engine.check_newsletters(db, settings, request, keychain(None), CLOCK) == [(bulletin.name, "cannot check: failed: no Admin API key")]
    posts.clear()
    assert engine.check_newsletters(db, settings, request, keychain(), CLOCK)[0][1].startswith(
        "gone: the newsletter's post was deleted from Ghost while 'scheduled for")


def test_with_nothing_waiting_the_check_needs_no_settings_and_no_network(tmp_path):
    db = store.connect(tmp_path / "s.sqlite")
    assert engine.check_newsletters(db, tmp_path / "missing.json", pytest.fail, pytest.fail) == []


def test_the_editors_email_lists_the_check_and_this_bulletin(tmp_path):
    bulletin = tmp_path / "bulletin-2027-02-10-1130.md"
    bulletin.write_text(BULLETIN)
    conf = {"to": ["editor@example.org"], "from": "t@example.com"}
    notes = "bulletin-2027-02-10-0600.md: failed: Ghost did not send the newsletter at its scheduled time; see x\nthis bulletin: draft ready in Ghost: y"
    text = mail.message(conf, bulletin, [], {}, dt.datetime(2027, 2, 10, 11, 35, tzinfo=MT), notes).get_body(("plain",)).get_content()
    assert "Ghost newsletter:\nbulletin-2027-02-10-0600.md: failed" in text and "this bulletin: draft ready" in text
    assert "Publishing it is the approval" in text            # this bulletin is only a draft, despite the failed one above


def test_a_send_that_reaches_nobody_has_failed(tmp_path):
    """Seen December 25: with a mistyped label in "segment", Ghost submitted the email to 0 members and called it done."""
    db, bulletin, settings = prepare(tmp_path, segment="label:tracker-tset")
    request, log, posts = fake_ghost(email={"status": "submitted", "email_count": 0, "recipient_filter": "label:tracker-tset"})
    state = run(db, bulletin, settings, request)
    assert state.startswith("failed: nobody received it: no subscriber of the newsletter matches the segment 'label:tracker-tset'")
    assert posts["p1"]["query"]["email_segment"] == ["label:tracker-tset"]


def test_a_label_segment_reaches_ghost_unchanged(tmp_path):
    db, bulletin, settings = prepare(tmp_path, segment="label:tracker-test")
    request, log, posts = fake_ghost(email={"status": "submitted", "email_count": 1})
    assert run(db, bulletin, settings, request) == "sent to 1 subscribers"
    assert posts["p1"]["query"] == {"newsletter": ["action-alerts"], "email_segment": ["label:tracker-test"]}


def test_a_day_with_no_bills_needing_action_is_still_sent(tmp_path):
    """Decided December 25: the daily newsletter goes out even when nothing needs doing."""
    db, bulletin, settings = prepare(tmp_path)
    bulletin.write_text("# January 19, 2027. No Bills Need Action\n\nAs of Tue Jan 19, 6:00 AM. Three other active bills need no action today.\n")
    request, log, posts = fake_ghost()
    assert run(db, bulletin, settings, request) == "sent"
    assert posts["p1"]["title"] == "January 19, 2027. No Bills Need Action"


# One morning newsletter, a second at midday only if something changed, none in the evening (decided December 25, 2026).

from nmleg import bulletin as B, status

DAY = lambda h, m=0: dt.datetime(2027, 2, 10, h, m, tzinfo=MT)
HJC = {"committee": "HJC", "starts": "2027-02-10T13:30:00-07:00", "room": "309"}


def snap(hearing=HJC, stage="committee", body="HJC", imminent=True):
    return {"stage": stage, "body": body, "imminent": imminent, "hearing": hearing}


def test_the_snapshot_holds_only_bills_needing_action_without_stalled_days():
    item = lambda b, h=None, stalled=None, stage="committee": {
        "bill": {"id": b}, "position": {"stage": stage, "body": "HJC"}, "hearing": h, "stalled": stalled, "deadlines": {}}
    entries = {b: {"recommendation": "support"} for b in ("HB1", "HB2", "HB3", "HB4")}
    items = [item("HB1", {**HJC, "bills": ["HB1"]}), item("HB2", stalled=9), item("HB3"), item("HB4", stage="done")]
    assert B.snapshot(entries, items) == {"HB1": snap(), "HB2": snap(hearing=None, imminent=False)}


@pytest.mark.parametrize("before, after, said", [
    ({}, {"HB1": snap()}, ["HB1 now needs action"]),
    ({}, {"HB2": snap(hearing=None, imminent=False)}, []),                                        # newly stalled: not urgent
    ({"HB1": snap()}, {"HB1": snap(hearing={**HJC, "room": "317"})}, ["HB1: its hearing changed"]),
    ({"HB1": snap()}, {"HB1": snap(hearing={**HJC, "starts": "2027-02-10T15:00:00-07:00"})}, ["HB1: its hearing changed"]),
    ({"HB1": snap()}, {"HB1": snap(hearing=None, stage="floor", body="H")}, ["HB1 has moved on"]),
    ({"HB1": snap()}, {}, ["HB1: its hearing is no longer on the schedule"]),                     # cancelled before 1:30
    ({"HB1": snap(hearing={**HJC, "starts": "2027-02-10T09:00:00-07:00"})}, {}, []),            # heard this morning
    ({"HB1": snap()}, {"HB1": snap()}, []),
])
def test_what_counts_as_a_change_readers_must_act_on(before, after, said):
    assert status.new_actions(before, after, DAY(11, 30)) == said


@pytest.mark.parametrize("now, made, changed, due, why", [
    (DAY(6), 0, [], True, "the day's newsletter"),
    (DAY(11, 30), 0, [], True, "the day's newsletter"),                       # the morning run failed or the Mac slept
    (DAY(8, 15), 1, ["x"], False, "today's newsletter has already been made"),
    (DAY(11, 30), 1, [], False, "nothing readers must act on has changed"),
    (DAY(11, 30), 1, ["HB1: its hearing changed"], True, "a second newsletter, because HB1: its hearing changed"),
    (DAY(15), 2, ["x"], False, "two newsletters have already gone out today"),
    (DAY(19), 0, ["x"], False, "the evening update sends no newsletter"),
])
def test_when_a_newsletter_is_due(now, made, changed, due, why):
    got = status.newsletter_due(now, made, changed)
    assert got[0] is due and got[1].startswith(why)


def test_a_day_of_scheduled_updates(tmp_path):
    db, _, settings = prepare(tmp_path)
    request, log, posts = fake_ghost()
    def update_at(now, snapshot):
        f = tmp_path / f"bulletin-{now:%Y-%m-%d-%H%M}.md"
        f.write_text(BULLETIN)
        store.put(db, "snapshots", {**store.load(db, "snapshots", {}), f.name: snapshot})
        return engine.daily_newsletter(db, now, f, settings, request=request, secret=keychain(), clock=CLOCK, wait=lambda s: None)
    assert update_at(DAY(6), {"HB1": snap()}) == ("the day's newsletter", "sent")
    assert update_at(DAY(11, 30), {"HB1": snap()}) == ("nothing readers must act on has changed since today's newsletter", None)
    assert update_at(DAY(19), {"HB1": snap(hearing={**HJC, "room": "317"})})[1] is None
    assert len(posts) == 1
    # The next day: a morning newsletter, then a second at midday because a hearing moved.
    tomorrow = lambda h, m=0: DAY(h, m) + dt.timedelta(days=1)
    assert update_at(tomorrow(6), {"HB1": snap()})[1] == "sent"
    why, sent = update_at(tomorrow(11, 30), {"HB1": snap(hearing={**HJC, "room": "317"})})
    assert (why, sent) == ("a second newsletter, because HB1: its hearing changed", "sent") and len(posts) == 3


def test_a_failed_morning_send_is_tried_again_at_midday(tmp_path):
    db, _, settings = prepare(tmp_path)
    request, log, posts = fake_ghost(fail={("POST", 1): "failed: HTTP 503"})
    f6, f11 = tmp_path / "bulletin-2027-02-10-0600.md", tmp_path / "bulletin-2027-02-10-1130.md"
    for f in (f6, f11):
        f.write_text(BULLETIN)
    store.put(db, "snapshots", {f6.name: {}, f11.name: {}})
    go = lambda now, f: engine.daily_newsletter(db, now, f, settings, request=request, secret=keychain(), clock=CLOCK, wait=lambda s: None)
    assert go(DAY(6), f6) == ("the day's newsletter", "failed: HTTP 503")
    assert go(DAY(11, 30), f11) == ("the day's newsletter", "sent")


def test_a_draft_counts_as_the_days_newsletter(tmp_path):
    db, _, settings = prepare(tmp_path, mode="draft")
    request, log, posts = fake_ghost()
    f6, f11 = tmp_path / "bulletin-2027-02-10-0600.md", tmp_path / "bulletin-2027-02-10-1130.md"
    for f in (f6, f11):
        f.write_text(BULLETIN)
    store.put(db, "snapshots", {f6.name: {"HB1": snap()}, f11.name: {"HB1": snap()}})
    go = lambda now, f: engine.daily_newsletter(db, now, f, settings, request=request, secret=keychain(), clock=CLOCK, wait=lambda s: None)
    assert go(DAY(6), f6)[1].startswith("draft ready")
    assert go(DAY(11, 30), f11)[1] is None


@pytest.mark.parametrize("ghost_line, subject, says", [
    ("this bulletin: sent to 212 subscribers (the day's newsletter)", "Sent to subscribers",
     ["was not approved first", "correct the post in Ghost", "View in browser", "send a short correction", "Email only"]),
    ("this bulletin: draft ready in Ghost: https://x . To send it, ...", "To approve in Ghost",
     ["Nothing has gone to subscribers", "Publishing it is the approval", "newsletter named with the link", "then Email only"]),
    ("this bulletin: no newsletter this time: nothing readers must act on has changed", "No newsletter",
     ["No newsletter this time: nothing readers must act on has changed.", "attached for reference only"]),
    ("this bulletin: failed: HTTP 503; the draft stays in Ghost: https://x", "Newsletter problem",
     ["did not go as planned: failed: HTTP 503", "Check it in Ghost"]),
    (None, "Draft for review", ["Nothing has been posted or sent"]),
])
def test_the_editors_email_follows_the_approval_model(tmp_path, ghost_line, subject, says):
    """Decided December 25: in draft mode publishing in Ghost is the approval; in send mode nothing is approved first and the
    editor corrects in Ghost. She also runs the site (December 27, 2026), so she is never told to forward anything."""
    bulletin = tmp_path / "bulletin-2027-02-10-0600.md"
    bulletin.write_text(BULLETIN)
    m = mail.message({"to": ["e@x.org"], "from": "t@x.org"}, bulletin, [], {}, dt.datetime(2027, 2, 10, 6, 5, tzinfo=MT), ghost_line)
    text = m.get_body(("plain",)).get_content()
    assert m["Subject"] == f"{subject}: February 10, 2027. Two Bills Need Action"
    assert all(s in text for s in says) and "master list page on the website was not touched" in text and "website operator" not in text
    assert "forward the bulletin" not in text.lower()


# The master list page, replaced in Ghost after each update (decided December 25, 2026).

URL = "https://www.landofaction.org/legislation/"
MASTER = "# Land of Action master list\n\nUpdated Wed Feb 10, 6:00 AM.\n\n**HB 1** No Action Needed as of February 10, 2027\n"


def fake_pages(pages=None, fail=None):
    """A Ghost holding site pages by slug. -> (request function, log, pages)"""
    pages = {"legislation": {"id": "pg1", "slug": "legislation", "title": "Legislation", "status": "published",
                             "updated_at": "2027-02-09T00:00:00.000Z", "lexical": ghost.lexical("Updated Tue Feb 9, 7:00 PM.\n\nold text")}} if pages is None else pages
    log = []
    def request(method, url, token, version, body=None):
        log.append((method, url.removeprefix(f"{SITE}/ghost/api/admin/"), body))
        if (fail or {}).get(method):
            return None, fail[method]
        if method == "GET":
            slug = url.split("/pages/slug/")[1].split("/")[0]
            return ({"pages": [pages[slug]]}, "ok") if slug in pages else (None, "failed: HTTP 404: Page not found.")
        page = next(p for p in pages.values() if url.endswith(f"/pages/{p['id']}/"))
        assert body["pages"][0]["updated_at"] == page["updated_at"] and set(body["pages"][0]) == {"lexical", "updated_at"}
        page.update(body["pages"][0], updated_at="2027-02-10T13:00:00.000Z")
        return {"pages": [page]}, "ok"
    return request, log, pages


def master_file(tmp_path, text=MASTER):
    f = tmp_path / "master-list.md"
    f.write_text(text)
    return f


def test_the_master_list_page_is_replaced_in_ghost_and_only_its_content_changes(tmp_path):
    _, _, settings = prepare(tmp_path)
    request, log, pages = fake_pages()
    page = lambda: engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK)
    assert page() == f"updated {URL}"
    card = json.loads(pages["legislation"]["lexical"])["root"]["children"][0]["markdown"]
    assert card.startswith("Updated Wed Feb 10") and "Land of Action master list" not in card       # the page keeps its own title
    assert pages["legislation"]["title"] == "Legislation" and pages["legislation"]["status"] == "published"
    assert [m for m, _, _ in log] == ["GET", "PUT"] and log[0][1] == "pages/slug/legislation/?formats=lexical"
    # The same text again changes nothing.
    assert page() == "unchanged" and [m for m, _, _ in log] == ["GET", "PUT", "GET"]


def with_blocks(*blocks):
    doc = json.loads(ghost.lexical(""))
    doc["root"]["children"] = list(blocks)
    return json.dumps(doc)


TEXT = {"type": "paragraph", "version": 1, "children": [{"type": "extended-text", "text": "Welcome", "version": 1}]}
IMAGE = {"type": "image", "version": 1, "src": "https://x/a.png"}
NOTE = {"type": "markdown", "version": 1, "markdown": "An editor's own Markdown."}
OLD = {"type": "markdown", "version": 1, "markdown": "Updated Tue Feb 9, 7:00 PM.\n\nold text"}
EMPTY = {"type": "paragraph", "version": 1, "children": []}


def test_blocks_the_editors_add_to_the_page_are_kept(tmp_path):
    _, _, settings = prepare(tmp_path)
    request, log, pages = fake_pages()
    pages["legislation"]["lexical"] = with_blocks(TEXT, NOTE, OLD, IMAGE)
    page = lambda: engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK)
    assert page() == f"updated {URL}"
    blocks = json.loads(pages["legislation"]["lexical"])["root"]["children"]
    assert [blocks[0], blocks[1], blocks[3]] == [TEXT, NOTE, IMAGE] and blocks[2]["markdown"] == ghost.split(MASTER)[1]
    assert page() == "unchanged"


@pytest.mark.parametrize("blocks, says", [((TEXT, NOTE), "the tracker's block is not on the page"), ((OLD, TEXT, OLD), "2 copies")])
def test_a_page_without_exactly_one_tracker_block_is_left_alone_and_reported(tmp_path, blocks, says):
    _, _, settings = prepare(tmp_path)
    request, log, pages = fake_pages()
    pages["legislation"]["lexical"] = with_blocks(*blocks)
    state = engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK)
    assert state.startswith("failed: ") and says in state and [m for m, _, _ in log] == ["GET"]


@pytest.mark.parametrize("lexical", [None, with_blocks(), with_blocks(EMPTY)])
def test_an_empty_page_gets_the_block(lexical):
    change = ghost.page_change({"lexical": lexical, "updated_at": "x"}, MASTER)
    assert [b["type"] for b in json.loads(change["pages"][0]["lexical"])["root"]["children"]] == ["markdown"]


def test_a_missing_page_is_reported_and_never_created(tmp_path):
    _, _, settings = prepare(tmp_path)
    request, log, pages = fake_pages(pages={})
    state = engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK)
    assert state.startswith(f"failed: Ghost has no page at {URL} (slug 'legislation'); make it there first")
    assert [m for m, _, _ in log] == ["GET"]


def test_a_draft_page_is_updated_but_said_not_to_be_on_the_site(tmp_path):
    _, _, settings = prepare(tmp_path)
    request, log, pages = fake_pages()
    pages["legislation"]["status"] = "draft"
    assert engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK).endswith(
        "(the page is draft in Ghost, so it is not on the site yet)")


def test_a_wrong_answer_or_failure_changes_nothing(tmp_path):
    _, _, settings = prepare(tmp_path)
    odd = lambda method, url, token, version, body=None: ({"pages": [{"id": "x", "slug": "home"}]}, "ok") if method == "GET" else pytest.fail()
    assert engine.update_master_page(settings, master_file(tmp_path), URL, odd, keychain(), CLOCK) == \
        "failed: Ghost did not answer with the master list page; nothing was changed"
    request, log, pages = fake_pages(fail={"PUT": "failed: HTTP 409: Saving failed! Someone else is editing this page."})
    assert engine.update_master_page(settings, master_file(tmp_path), URL, request, keychain(), CLOCK).startswith("failed: HTTP 409")
    assert engine.update_master_page(settings, master_file(tmp_path), URL, pytest.fail, keychain(None), CLOCK) == "failed: no Admin API key"


def test_the_page_update_can_be_switched_off(tmp_path):
    _, _, settings = prepare(tmp_path, master_page=False)
    assert engine.update_master_page(settings, master_file(tmp_path), URL, pytest.fail, keychain(), CLOCK) == \
        "not updated: master_page is false in ghost.json"


def test_the_page_slug_comes_from_its_address():
    assert ghost.page_slug("https://www.landofaction.org/legislation/") == "legislation"
    assert ghost.page_slug("https://www.landofaction.org/take-action/bills") == "bills"


@pytest.mark.parametrize("page_line, says", [("master list page: updated https://x/legislation/", "has been updated"),
                                             ("master list page: unchanged", "already matched"),
                                             ("master list page: failed: HTTP 503", "could not be updated (see below), so it may be out of date")])
def test_the_editors_email_says_what_happened_to_the_master_list_page(tmp_path, page_line, says):
    bulletin = tmp_path / "bulletin-2027-02-10-0600.md"
    bulletin.write_text(BULLETIN)
    notes = f"this bulletin: sent to 212 subscribers (the day's newsletter)\n{page_line}"
    text = mail.message({"to": ["e@x.org"], "from": "t@x.org"}, bulletin, [], {}, dt.datetime(2027, 2, 10, 6, 5, tzinfo=MT), notes)
    text = text.get_body(("plain",)).get_content()
    assert says in text and ("forward" in text) == ("forward" in says)


# The newsletter's photo: the master list page's feature image (decided December 27, 2026).

PHOTO = {"feature_image": "https://x/roundhouse.jpg", "feature_image_alt": "The State Capitol", "feature_image_caption": "Photo: A. Person"}


def with_page(page, state="ok"):
    """fake_ghost, which also answers for the master list page."""
    request, log, posts = fake_ghost()
    def both(method, url, token, version, body=None):
        if "/pages/slug/legislation/" in url:
            assert method == "GET"
            return ({"pages": [page]}, "ok") if page else (None, state)
        return request(method, url, token, version, body)
    return both, posts


def with_photo(tmp_path, page, mode="draft", state="ok"):
    db, bulletin, settings = prepare(tmp_path)
    request, posts = with_page(page, state)
    said = engine.send_newsletter(db, bulletin, settings, mode, request=request, secret=keychain(), clock=CLOCK, wait=lambda s: None, page_url=URL)
    return said, posts["p1"]


def test_the_newsletter_takes_the_pages_photo_with_its_description_and_credit(tmp_path):
    said, post = with_photo(tmp_path, {"slug": "legislation", **PHOTO})
    assert {k: post[k] for k in PHOTO} == PHOTO and post["email_only"] and "photo" not in said


def test_a_page_without_a_photo_gives_a_newsletter_without_one(tmp_path):
    said, post = with_photo(tmp_path, {"slug": "legislation", "feature_image": None, "feature_image_caption": "left over"})
    assert not any(k in post for k in PHOTO) and "photo" not in said


@pytest.mark.parametrize("mode, starts", [("draft", "draft ready"), ("send", "sent")])
def test_a_photo_that_cannot_be_read_is_reported_and_never_stops_the_newsletter(tmp_path, mode, starts):
    said, post = with_photo(tmp_path, None, mode, "failed: HTTP 503")
    assert said.startswith(starts) and "no photo" in said and "HTTP 503" in said and "feature_image" not in post


def test_the_newsletters_author_is_the_account_in_the_settings(tmp_path):
    """Without one Ghost names the site's owner (seen December 27, 2026)."""
    db, bulletin, settings = prepare(tmp_path, author="land")
    request, log, posts = fake_ghost()
    assert "author" not in run(db, bulletin, settings, request, mode="draft") and posts["p1"]["authors"] == [{"slug": "land"}]
    assert "authors" not in ghost.draft(BULLETIN)["posts"][0]


def test_an_author_ghost_does_not_accept_is_reported_and_never_stops_the_newsletter(tmp_path):
    db, bulletin, settings = prepare(tmp_path, author="nobody")
    request, log, posts = fake_ghost()
    def owner(method, url, token, version, body=None):
        got, state = request(method, url, token, version, body)
        got["posts"][0]["authors"] = [{"slug": "owner"}]
        return got, state
    said = run(db, bulletin, settings, owner, mode="send")
    assert said.startswith("sent") and "did not set its author to 'nobody'" in said
