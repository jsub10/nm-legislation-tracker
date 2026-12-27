"""The scheduled update from the command line, with the network replaced. An empty master list is a normal state, not a failure."""
import sys

import pytest

from nmleg import __main__ as cli, engine, masterlist

HEADER = ",".join(masterlist.COLUMNS) + "\n"


@pytest.mark.parametrize("rows, status, waiting", [
    ("", 0, True),                                      # no bills yet
    ("not a bill,support,,,,,,,\n", 1, False),          # a row that cannot be used must not pass quietly
])
def test_an_empty_master_list_writes_and_sends_nothing(tmp_path, monkeypatch, capsys, rows, status, waiting):
    (tmp_path / "master-list.csv").write_text(HEADER + rows)
    unused = lambda *a, **k: pytest.fail("Ghost or email was used")
    for name in ("send_newsletter", "update_master_page", "send_draft"):
        monkeypatch.setattr(engine, name, unused)
    monkeypatch.setattr(engine, "master_list", lambda: tmp_path / "master-list.csv")
    monkeypatch.setattr(engine, "collect", lambda now, cache: ({}, [], []))
    monkeypatch.setattr(engine, "check_news", lambda *a, **k: ({o: "read" for o, _ in cli.news.OUTLETS}, {o: 0 for o, _ in cli.news.OUTLETS}))
    monkeypatch.setattr(engine, "check_newsletters", lambda *a, **k: [])
    monkeypatch.setattr(sys, "argv", ["nmleg", "--home", str(tmp_path / "var"), "--at", "2027-01-04T06:00", "update", "--ghost", "--mail"])
    assert cli.main() == status
    assert ("Nothing goes to Ghost or by email" in capsys.readouterr().out) is waiting
    assert not list((tmp_path / "var").glob("out/*"))
