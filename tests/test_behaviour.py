import pytest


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
