import sys
import types

import pytest

# pybgpstream is only available inside the Docker image; stub it so the module
# can be imported in a plain Python environment for testing.
sys.modules.setdefault("pybgpstream", types.ModuleType("pybgpstream"))

import pybgpstream_print  # noqa: E402

PREFIX = "185.70.40.0/24"


def announcement(as_path="1299 3356 1221", prefix=PREFIX):
    return types.SimpleNamespace(type="A", fields={"prefix": prefix, "as-path": as_path})


class Record(list):
    """A stand-in for a BGPRecord: a list of elements with a status."""

    status = "valid"


class Tool:
    """Runs main() against a fake stream and a fake urlopen: nothing leaves the machine."""

    def __init__(self, monkeypatch):
        self.monkeypatch = monkeypatch
        self.records = [Record([announcement()])]
        self.streams = []  # keyword arguments of every stream opened
        self.requests = []  # every Discord request that would have been sent
        tool = self

        class Stream:
            def __init__(self, **kwargs):
                tool.streams.append(kwargs)
                assert len(tool.streams) <= 50, "the review never ends"

            def add_filter(self, *args):
                pass

            def records(self):
                return iter(tool.records)

            def __iter__(self):
                for record in tool.records:
                    yield from record

        monkeypatch.setattr(pybgpstream_print.pybgpstream, "BGPStream", Stream, raising=False)
        monkeypatch.setattr(
            pybgpstream_print.urllib.request,
            "urlopen",
            lambda req, timeout=None: tool.requests.append(req),
        )
        monkeypatch.delenv("DISCORD_WEBHOOK_URL", raising=False)

    def webhook(self, url="https://discord.invalid/hook"):
        self.monkeypatch.setenv("DISCORD_WEBHOOK_URL", url)

    def run(
        self,
        prefix=PREFIX,
        asn="62371",
        start="2020-09-29 16:00:00",
        stop="2020-09-29 16:30:00",
        extra=(),
    ):
        argv = ["x", "--prefix", prefix, "--authorized-as", asn, "--start", start, "--stop", stop]
        self.monkeypatch.setattr(sys, "argv", argv + list(extra))
        pybgpstream_print.main()


@pytest.fixture
def tool(monkeypatch):
    return Tool(monkeypatch)
