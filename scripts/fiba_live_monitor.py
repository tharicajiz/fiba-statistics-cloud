#!/usr/bin/env python3
"""Read-only FIBA LiveStats TV feed monitor.

Opens one TCP connection to the configured FIBA TV Feed endpoint, subscribes
to the same feed types as the existing receiver, and displays live match data.
It does NOT forward to the cloud, write files, or touch Ultra Scorer UDP.
"""
import json
import socket
import sys
import time

DEFAULT_HOST = "172.16.15.115"
DEFAULT_PORT = 7677
SUBSCRIPTION = {
    "type": "parameters",
    "types": "st, se, ac, mi, te, of, su, box, pbp, cs, sd, sc",
}

def text(value, fallback="-"):
    if value is None or value == "":
        return fallback
    return str(value)

def show_match(match_info, teams, status, last_feed):
    match = match_info.get("match", {}) if isinstance(match_info, dict) else {}
    competition = match_info.get("competition", {}) if isinstance(match_info, dict) else {}
    venue = match_info.get("venue", {}) if isinstance(match_info, dict) else {}

    print("\n" + "=" * 72)
    print(" FIBA LIVE MATCH MONITOR")
    print("=" * 72)
    print("Competition :", text(competition.get("competitionName")))
    print("Match       :", text(match.get("matchName")))
    print("Match No.   :", text(match.get("matchNumber")))
    print("Match ID    :", text(match.get("matchId")))
    print("Venue       :", text(venue.get("venueName")))
    print("Location    :", text(venue.get("suburb")))
    print("-" * 72)

    team_rows = teams.get("teams", []) if isinstance(teams, dict) else []
    names = {}
    for team in team_rows:
        number = team.get("teamNumber")
        detail = team.get("detail", {})
        names[number] = detail.get("teamName") or detail.get("teamNickname") or f"Team {number}"

    scores = status.get("scores", []) if isinstance(status, dict) else []
    if scores:
        print("LIVE SCORE")
        for row in sorted(scores, key=lambda x: x.get("teamNumber", 0)):
            number = row.get("teamNumber")
            name = names.get(number, f"Team {number}")
            print(f"  {name:<28} {text(row.get('score'), '0'):>5}   "
                  f"Fouls: {text(row.get('teamFouls', row.get('fouls')), '0')}   "
                  f"Timeouts: {text(row.get('timeoutsRemaining'), '-')}")
    else:
        print("LIVE SCORE  : waiting for status feed")

    period = status.get("period", {}) if isinstance(status, dict) else {}
    print("-" * 72)
    print("Game status :", text(status.get("status")) if status else "Waiting")
    print("Period      :", text(period.get("current")) if period else "-")
    print("Clock       :", text(status.get("clock")) if status else "-")
    print("Clock run   :", text(status.get("clockRunning")) if status else "-")
    print("Possession  :", text(status.get("possession")) if status else "-")
    print("Last feed   :", text(last_feed))
    print("=" * 72)
    print("Listening for live updates... Press Ctrl+C to stop.\n")

def parse_stream(sock, host, port):
    buffer = ""
    decoder = json.JSONDecoder()
    match_info = {}
    teams = {}
    status = {}
    last_feed = "TCP connected; waiting for first feed"
    print(f"\n[CONNECTED] {host}:{port}")
    sock.sendall((json.dumps(SUBSCRIPTION, separators=(",", ":")) + "\n").encode("utf-8"))
    print("[SUBSCRIBED] status, match information, teams, boxscore, play-by-play, schedule...")

    while True:
        chunk = sock.recv(65536)
        if not chunk:
            raise ConnectionError("FIBA TV Feed closed the TCP connection")
        buffer += chunk.decode("utf-8", errors="strict")

        while True:
            buffer = buffer.lstrip()
            if not buffer:
                break
            try:
                message, end = decoder.raw_decode(buffer)
            except json.JSONDecodeError:
                break
            buffer = buffer[end:]
            if not isinstance(message, dict):
                continue

            feed_type = str(message.get("type", "")).lower()
            if feed_type == "ping":
                print("[PING] feed heartbeat received")
                continue
            if feed_type == "parameters":
                print("[READY] FIBA TV subscription response received")
                continue
            if feed_type == "matchinformation":
                match_info = message
                last_feed = "matchInformation"
                show_match(match_info, teams, status, last_feed)
            elif feed_type == "teams":
                teams = message
                last_feed = "teams"
                show_match(match_info, teams, status, last_feed)
            elif feed_type == "status":
                status = message
                last_feed = "status"
                show_match(match_info, teams, status, last_feed)
            else:
                last_feed = feed_type or "unknown"
                print(f"[FEED] {text(message.get('type'), 'unknown')} received")

def main():
    host = input(f"FIBA TV IP [{DEFAULT_HOST}]: ").strip() or DEFAULT_HOST
    port_raw = input(f"TCP Port [{DEFAULT_PORT}]: ").strip() or str(DEFAULT_PORT)
    try:
        port = int(port_raw)
        if not (1 <= port <= 65535):
            raise ValueError
    except ValueError:
        print("[ERROR] Port must be a number from 1 to 65535.")
        sys.exit(2)

    print(f"\n[CHECK] Connecting to {host}:{port} ...")
    try:
        with socket.create_connection((host, port), timeout=8) as sock:
            sock.settimeout(None)
            parse_stream(sock, host, port)
    except KeyboardInterrupt:
        print("\n[STOPPED] Monitor stopped by user.")
    except (OSError, UnicodeError, ConnectionError) as exc:
        print(f"\n[CONNECTION FAILED] {type(exc).__name__}: {exc}")
        print("Check that the FIBA TV Client is open, Feed Server is enabled,")
        print("the IP/port are correct, and both PCs can reach each other on the LAN.")
        sys.exit(1)

if __name__ == "__main__":
    main()
