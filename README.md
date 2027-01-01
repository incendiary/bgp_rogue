# bgp-rogue

[![CI](https://github.com/incendiary/bgp_rogue/actions/workflows/ci.yml/badge.svg)](https://github.com/incendiary/bgp_rogue/actions/workflows/ci.yml)

A containerised BGP prefix hijack detector. It streams historical BGP route announcements via [pybgpstream](https://bgpstream.caida.org/docs/tools/pybgpstream) and flags any origin AS that is not in your authorised list — a strong signal of a route hijack.

**Authorised use only.** Use this tool only for networks you own or are authorised to monitor, and for research or education. It comes with no warranty, and you are responsible for how you use it.

---

## Background

BGP (Border Gateway Protocol) is the routing protocol that connects autonomous systems (ASes) on the internet. Because BGP has no built-in origin validation, a rogue AS can announce a prefix it does not own and attract traffic meant for the legitimate owner — a **BGP hijack**. This tool replays archived BGP update data from a RouteViews/RIPE RIS collector and reports every announcement where the origin AS was not the expected one.

---

## Architecture

```
pybgpstream (CAIDA BGPStream API)
        │
        ▼
RIPE RIS collector (rrc00)
        │  BGP UPDATE messages (archived)
        ▼
 pybgpstream_print.py
        │
        ├─ for each UPDATE: extract origin AS from AS path
        │
        └─ origin AS ∉ authorized list?
                └─ YES → print "*** Potential Hijack ***"
```

If no data at all could be read (for example, a mistyped collector name), the script says so and exits with a non-zero status.

The script chunks the review window into `--interval`-minute slices and processes each slice sequentially, printing progress as it goes. Only the RIPE RIS `rrc00` collector is used by default; choose others with `--collector`.

---

## Prerequisites

- [Docker](https://docs.docker.com/get-docker/)

No local Python environment is required — all dependencies are bundled in the image.

---

## Setup

```sh
git clone https://github.com/incendiary/bgp_rogue.git
cd bgp_rogue
docker build -t bgprogue .
```

---

## Usage

```sh
docker run bgprogue \
  --prefix    <PREFIX> \
  --authorized-as <ASN> \
  --start     "YYYY-MM-DD HH:MM:SS" \
  --stop      "YYYY-MM-DD HH:MM:SS" \
  [--interval <MINUTES>]
```

| Flag | Required | Description |
|---|---|---|
| `--prefix` | Yes | IP prefix to monitor. Repeatable for multiple prefixes. |
| `--authorized-as` | Yes | AS number authorised to announce the prefix. Repeatable. |
| `--start` | Yes | Start of the review window (`YYYY-MM-DD HH:MM:SS`). |
| `--stop` | Yes | End of the review window (`YYYY-MM-DD HH:MM:SS`). |
| `--interval` | No | Chunk size in minutes (default: `180`). |
| `--collector` | No | BGP collector to query (repeatable, default: `rrc00`). See [collector list](http://www.routeviews.org/routeviews/index.php/collectors/). |

**Run once per network owner.** Every `--authorized-as` applies to every `--prefix`, so if one run covers prefixes belonging to different owners, one of them announcing another's prefix is not reported.

### Example — BGPStream event [#251745](http://bgpstream.com/event/251745)

`185.70.40.0/24` (owned by AS62371) was hijacked by AS1221 on 29 Sep 2020.

```sh
docker run bgprogue \
  --prefix 185.70.40.0/24 \
  --authorized-as 62371 \
  --start "2020-09-29 16:00:00" \
  --stop  "2020-09-29 18:59:59"
```

Expected output when a hijack is detected:

```
currently reviewing from 2020-09-29 16:00:00 UTC to 2020-09-29 18:59:59 UTC
Got Stream
Announcement found: 185.70.40.0/24 - 1299 3356 1221 - 1221
*** Potential Hijack ***
 prefix 185.70.40.0/24 by as 1221
```

---

## Discord Alerting

Set the `DISCORD_WEBHOOK_URL` environment variable to receive a message in a Discord channel when a potential hijack is detected, once for each prefix and origin AS in a run:

```sh
docker run -e DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/YOUR/WEBHOOK bgprogue \
  --prefix 185.70.40.0/24 --authorized-as 62371 \
  --start "2020-09-29 16:00:00" --stop "2020-09-29 18:59:59"
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for Docker Compose setup and webhook creation instructions.

---

## Development

The project uses [Ruff](https://docs.astral.sh/ruff/) for linting and formatting, enforced via [pre-commit](https://pre-commit.com/) hooks (including [Gitleaks](https://github.com/gitleaks/gitleaks) for secret scanning).

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install pre-commit
pre-commit install
```

To run the tests (pybgpstream is stubbed, so they need no BGP data or network):

```sh
pip install pytest
pytest
```

---

## Roadmap

| # | Status | Description |
|---|---|---|
| 1 | ✅ Done | Secret scan — confirmed no credentials in working tree or git history |
| 2 | ✅ Done | Refactor: replace hardcoded event parameters with CLI arguments (`argparse`) |
| 3 | ✅ Done | Tooling: Ruff, Gitleaks pre-commit hooks, `pyproject.toml` |
| 4 | ✅ Done | Documentation: professional README with architecture, usage, and roadmap |
| 5 | ✅ Done | Pin Docker base image to a digest for reproducible builds |
| 6 | ✅ Done | GitHub Actions CI workflow (lint + Docker build) |
| 7 | ✅ [#1](https://github.com/incendiary/bgp_rogue/issues/1) | Add unit tests for hijack detection logic |
| 8 | ✅ Done | Support configurable collectors via `--collector` flag |
| [#4](https://github.com/incendiary/bgp_rogue/issues/4) | ✅ Done | Discord webhook alerting on hijack detection (set `DISCORD_WEBHOOK_URL`) |
| [#5](https://github.com/incendiary/bgp_rogue/issues/5) | ✅ Done | Containerised deployment guide (`DEPLOYMENT.md`) |
| 9 | 🔲 Planned | ASN-to-org name enrichment — resolve origin AS to operator name via bgpview.io API for human-readable hijack alerts |

---

---

> **Note:** Claude was used to help uplift this older project for public release. Things should work, but in some cases I haven't been able to check end-to-end. PRs and fixes are very welcome.

## Credits

Built on [BGPStream and pybgpstream](https://bgpstream.caida.org/) by CAIDA. The Dockerfile and script were adapted from a CAIDA example: see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

GPL-3.0 License © [incendiary](https://github.com/incendiary)
