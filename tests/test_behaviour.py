import types

import pytest

from tests.conftest import PREFIX, Record, announcement


def test_discord_request_names_the_tool(tool):
    tool.webhook()
    tool.run()
    assert tool.requests[0].get_header("User-agent") == "bgp-rogue"


@pytest.mark.parametrize(
    "url", ["discord.invalid/api/webhooks/1/dummy-token", "ftp://x/dummy-token"]
)
def test_webhook_without_https_is_refused_without_printing_it(tool, capsys, url):
    tool.webhook(url)
    with pytest.raises(SystemExit) as exc:
        tool.run()
    assert exc.value.code == 2
    assert not tool.streams
    assert "dummy-token" not in "".join(capsys.readouterr())


@pytest.mark.parametrize("prefix", ["185.70.40.0", "185.70.40.1/24", "not-a-prefix/24"])
def test_prefix_must_be_a_network_with_its_mask(tool, prefix):
    with pytest.raises(SystemExit) as exc:
        tool.run(prefix=prefix)
    assert exc.value.code == 2
    assert not tool.streams


@pytest.mark.parametrize("asn", ["AS62371", "as62371", "62371"])
def test_as_number_may_carry_the_as_prefix(tool, capsys, asn):
    tool.records = [Record([announcement("1299 62371")])]
    tool.run(asn=asn)
    assert "Potential Hijack" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "bad",
    [
        {"asn": "AS"},
        {"asn": "example"},
        {"extra": ["--interval", "0"]},
        {"extra": ["--interval", "-5"]},
        {"start": "2020-09-29 16:30:00", "stop": "2020-09-29 16:00:00"},
        {"start": "2020-09-29 16:00:00", "stop": "2020-09-29 16:00:00"},
        {"start": "29/09/2020"},
    ],
)
def test_bad_argument_exits_with_a_usage_error(tool, bad):
    with pytest.raises(SystemExit) as exc:
        tool.run(**bad)
    assert exc.value.code == 2
    assert not tool.streams


def _windows(tool):
    return [(s["from_time"][11:19], s["until_time"][11:19]) for s in tool.streams]


def test_review_ends_at_stop(tool):
    tool.run()
    assert _windows(tool) == [("16:00:00", "16:30:00")]


def test_slices_do_not_share_a_boundary_second(tool):
    tool.run(extra=["--interval", "10"])
    assert _windows(tool) == [
        ("16:00:00", "16:10:00"),
        ("16:10:01", "16:20:01"),
        ("16:20:02", "16:30:00"),
    ]


def test_last_second_is_read_when_a_slice_ends_just_before_stop(tool):
    tool.run(stop="2020-09-29 16:10:01", extra=["--interval", "10"])
    assert _windows(tool)[-1] == ("16:10:01", "16:10:01")


def test_one_discord_post_per_prefix_and_origin(tool, capsys):
    tool.webhook()
    tool.records = [Record([announcement()] * 300), Record([announcement("1299 64500")])]
    tool.run(extra=["--interval", "10"])  # three slices
    assert len(tool.requests) == 2
    assert capsys.readouterr().out.count("Potential Hijack") == 903


def test_failed_discord_post_is_tried_again(tool, monkeypatch):
    attempts = []

    def urlopen(req, timeout=None):
        attempts.append(req)
        if len(attempts) == 1:
            raise OSError("rate limited")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    tool.webhook()
    tool.records = [Record([announcement()] * 3)]
    tool.run()
    assert len(attempts) == 2


@pytest.mark.parametrize("status", ["valid", "corrupted-source"])
def test_review_that_reads_no_data_says_so_and_fails(tool, status):
    empty = Record()
    empty.status = status
    tool.records = [] if status == "valid" else [empty]
    with pytest.raises(SystemExit) as exc:
        tool.run()
    assert "No BGP data was read" in str(exc.value.code)


def test_quiet_window_with_data_is_not_a_failure(tool):
    tool.records = [Record()]  # data read, nothing matched the prefix filter
    tool.run()


@pytest.mark.parametrize(
    "origin, hijack",
    [("{62371}", False), ("{62371,99999}", False), ("{62371,1221}", True), ("{1221}", True)],
)
def test_as_set_origin_is_checked_member_by_member(tool, capsys, origin, hijack):
    tool.records = [Record([announcement(f"1299 {origin}")])]
    tool.run(extra=["--authorized-as", "99999"])
    assert ("Potential Hijack" in capsys.readouterr().out) is hijack


def test_withdrawal_prints_nothing_about_as_path(tool, capsys):
    withdrawal = types.SimpleNamespace(type="W", fields={"prefix": PREFIX})
    tool.records = [Record([withdrawal])]
    tool.run()
    out = capsys.readouterr().out
    assert "as-path" not in out
    assert "Potential Hijack" not in out


def test_announcements_are_not_labelled_expected(tool, capsys):
    tool.run()
    out = capsys.readouterr().out
    assert "Announcement found: " in out
    assert "Expected" not in out
