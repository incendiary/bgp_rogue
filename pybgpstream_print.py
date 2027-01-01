#!/usr/bin/env python
import argparse
import datetime
import http.client
import ipaddress
import json as _json
import os
import re
import sys
import urllib.request

import pybgpstream


def _webhook_url() -> str:
    return os.environ.get("DISCORD_WEBHOOK_URL", "").strip()


def _send_discord_alert(message: str) -> bool:
    """Send a message to Discord via webhook. No-op if DISCORD_WEBHOOK_URL is unset.

    Returns False if the message was not delivered.
    """
    url = _webhook_url()
    if not url:
        return True
    payload = _json.dumps({"content": message}).encode()
    # Discord refuses Python's default User-Agent
    headers = {"Content-Type": "application/json", "User-Agent": "bgp-rogue"}
    try:
        req = urllib.request.Request(url, data=payload, headers=headers)
        urllib.request.urlopen(req, timeout=5)
    except (OSError, ValueError, http.client.HTTPException) as exc:
        # only OSError text is safe to print: the others can quote the URL and its token
        reason = exc if isinstance(exc, OSError) else type(exc).__name__
        print(f"[!] Discord alert failed: {reason}", flush=True)
        return False
    return True


def _check_elem(elem, list_of_auth_as):
    pref = elem.fields["prefix"]
    aspath = elem.fields["as-path"]
    asorin = aspath.split(" ")[-1]
    # an AS set origin reads "{a,b}": every member must be authorised
    is_hijack = any(asn not in list_of_auth_as for asn in asorin.strip("{}").split(","))
    return pref, aspath, asorin, is_hijack


def generate_streams(list_of_prefix, list_of_auth_as, start, end, collectors, alerted):
    from_time = start.strftime("%Y-%m-%d %H:%M:%S UTC")
    until_time = end.strftime("%Y-%m-%d %H:%M:%S UTC")

    print("currently reviewing from {} to {}".format(from_time, until_time), end="\n", flush=True)

    stream = pybgpstream.BGPStream(
        from_time=from_time,
        until_time=until_time,
        collectors=collectors,  # http://www.routeviews.org/routeviews/index.php/collectors/
        record_type="updates",
    )
    for prefix in list_of_prefix:
        stream.add_filter("prefix-more", prefix)

    print("Got Stream", end="\n", flush=True)

    records = 0
    for record in stream.records():
        records += record.status == "valid"
        for elem in record:
            if elem.type != "A":  # withdrawals and peer states have no AS path
                continue
            try:
                pref, aspath, asorin, is_hijack = _check_elem(elem, list_of_auth_as)
                print(f"Announcement found: {pref} - {aspath} - {asorin}", flush=True)
                if is_hijack:
                    alert = f"*** Potential Hijack ***\n prefix {pref} by as {asorin}"
                    print(alert)
                    # one delivered message per (prefix, origin), to stay within Discord rate limits
                    if (pref, asorin) not in alerted and _send_discord_alert(alert):
                        alerted.add((pref, asorin))
                    print(elem)

            except KeyError as e:
                print(e)
                print(elem, end="\n", flush=True)
    return records


def search_streams(start_time, stop_time, list_of_auth_as, list_of_prefixes, interval, collectors):
    print("looking from {} to {}".format(start_time, stop_time), end="\n", flush=True)

    start = start_time
    alerted = set()
    records = 0
    while start <= stop_time:
        end = min(start + datetime.timedelta(minutes=interval), stop_time)
        records += generate_streams(
            list_of_prefixes, list_of_auth_as, start, end, collectors, alerted
        )
        # BGPStream includes both ends of a window, so the next one starts a second later
        start = end + datetime.timedelta(seconds=1)

    if not records:
        sys.exit("[!] No BGP data was read. Check --collector, --start and --stop.")


def _prefix(value):
    try:
        if "/" in value:
            return str(ipaddress.ip_network(value))
    except ValueError:
        pass
    raise argparse.ArgumentTypeError(f"{value!r} is not a network prefix such as 185.70.40.0/24")


def _asn(value):
    match = re.fullmatch(r"(?:AS)?([0-9]+)", value, re.IGNORECASE)
    if not match:
        raise argparse.ArgumentTypeError(f"{value!r} is not an AS number such as 62371")
    return str(int(match.group(1)))


def _datetime(value):
    try:
        return datetime.datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        raise argparse.ArgumentTypeError(f'{value!r} is not "YYYY-MM-DD HH:MM:SS"') from None


def _minutes(value):
    if not re.fullmatch(r"[0-9]+", value) or int(value) < 1:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number of minutes above 0")
    return int(value)


def main():
    parser = argparse.ArgumentParser(
        description="Detect BGP prefix hijacks by monitoring route announcements.",
        epilog="Run once per network owner: every --authorized-as applies to every --prefix.",
    )
    parser.add_argument(
        "--prefix",
        dest="prefixes",
        action="append",
        required=True,
        type=_prefix,
        metavar="PREFIX",
        help="IP prefix to monitor (repeatable, e.g. --prefix 185.70.40.0/24)",
    )
    parser.add_argument(
        "--authorized-as",
        dest="authorized_as",
        action="append",
        required=True,
        type=_asn,
        metavar="ASN",
        help="AS number authorised to announce the prefix (repeatable)",
    )
    parser.add_argument(
        "--start",
        required=True,
        type=_datetime,
        metavar="DATETIME",
        help='Start of the review window, e.g. "2020-09-29 16:00:00"',
    )
    parser.add_argument(
        "--stop",
        required=True,
        type=_datetime,
        metavar="DATETIME",
        help='End of the review window, e.g. "2020-09-29 18:59:59"',
    )
    parser.add_argument(
        "--interval",
        type=_minutes,
        default=180,
        metavar="MINUTES",
        help="Stream chunk size in minutes (default: 180)",
    )
    parser.add_argument(
        "--collector",
        dest="collectors",
        action="append",
        default=None,
        metavar="COLLECTOR",
        help="BGP collector to query (repeatable, default: rrc00). "
        "See routeviews.org/routeviews/index.php/collectors/",
    )
    args = parser.parse_args()
    if args.start >= args.stop:
        parser.error("--start must be earlier than --stop")
    if _webhook_url() and not _webhook_url().lower().startswith("https://"):
        parser.error("DISCORD_WEBHOOK_URL must start with https://")

    search_streams(
        start_time=args.start,
        stop_time=args.stop,
        list_of_auth_as=args.authorized_as,
        list_of_prefixes=args.prefixes,
        interval=args.interval,
        collectors=args.collectors or ["rrc00"],
    )


if __name__ == "__main__":
    main()
