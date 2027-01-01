import pytest

from tests.conftest import Record, announcement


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
