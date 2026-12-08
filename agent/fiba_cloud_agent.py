#!/usr/bin/env python3
"""FIBA TV TCP receiver -> IP-independent JSON ingestion agent.

The configured host is only the TCP connection destination. Match identity and
database storage are derived from match IDs inside the received FIBA JSON feeds,
never from the TV Client IP. Cloud DB is the system of record. A local JSONL
spool is only a temporary retry queue and is drained after successful delivery.
"""
import hashlib
import json
import os
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SERVER_IP = os.getenv("FIBA_TV_HOST", "172.16.15.201")
SERVER_PORT = int(os.getenv("FIBA_TV_PORT", "7677"))
API_URL = os.getenv("FIBA_CLOUD_API_URL", "")
API_KEY = os.getenv("FIBA_AGENT_API_KEY", "")
AGENT_ID = os.getenv("FIBA_AGENT_ID", socket.gethostname())
RECONNECT_SECONDS = int(os.getenv("FIBA_RECONNECT_SECONDS", "5"))
SPOOL_PATH = Path(os.getenv("FIBA_SPOOL_PATH", "./spool/pending.jsonl"))

FEEDS = {
    "st": ("status", "01-status"), "se": ("setup", "02-setup"),
    "ac": ("action", "03-actions"), "mi": ("matchInformation", "04-match-information"),
    "te": ("teams", "05-teams-players"), "of": ("officials", "06-officials"),
    "su": ("summary", "07-summary"), "box": ("boxscore", "08-boxscore"),
    "pbp": ("playbyplay", "09-play-by-play"), "cs": ("competitionStatistics", "10-competition-statistics"),
    "sd": ("standings", "11-standings"), "sc": ("schedule", "12-schedule"),
}
SUBSCRIPTION = {"type": "parameters", "types": "st, se, ac, mi, te, of, su, box, pbp, cs, sd, sc"}


def validate_config():
    if not API_URL.startswith("https://") and not API_URL.startswith("http://localhost") and not API_URL.startswith("http://127.0.0.1"):
        raise SystemExit("Set FIBA_CLOUD_API_URL to an HTTPS endpoint (HTTP is allowed only for localhost development).")


def post_payload(envelope):
    body = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if API_KEY:
        headers["X-Agent-API-Key"] = API_KEY
    request = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


def enqueue(envelope):
    SPOOL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SPOOL_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(envelope, ensure_ascii=False) + "\n")


def drain_spool():
    if not SPOOL_PATH.exists():
        return
    try:
        lines = SPOOL_PATH.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        print(f"[SPOOL] cannot read retry queue: {exc}")
        return
    pending = []
    for line in lines:
        if not line.strip():
            continue
        try:
            envelope = json.loads(line)
            post_payload(envelope)
            print(f"[CLOUD] delivered queued {envelope.get('message', {}).get('type', 'unknown')}")
        except Exception:
            pending.append(line)
    temp = SPOOL_PATH.with_suffix(SPOOL_PATH.suffix + ".tmp")
    temp.write_text("\n".join(pending) + ("\n" if pending else ""), encoding="utf-8")
    temp.replace(SPOOL_PATH)


def forward_message(message, current_match_id):
    envelope = {
        "message": message,
        "matchId": current_match_id,
        "receivedAtUtc": datetime.now(timezone.utc).isoformat(),
        "agentId": AGENT_ID,
    }
    # Persist to retry queue first, then attempt delivery. Queue is not the
    # primary database and is deleted as soon as the cloud acknowledges it.
    enqueue(envelope)
    drain_spool()


def process_buffer(buffer, current_match_id):
    decoder = json.JSONDecoder()
    while True:
        buffer = buffer.lstrip()
        if not buffer:
            return "", current_match_id
        try:
            obj, end = decoder.raw_decode(buffer)
        except json.JSONDecodeError:
            return buffer, current_match_id
        buffer = buffer[end:]
        if not isinstance(obj, dict):
            continue
        if str(obj.get("type", "")).lower() == "matchinformation":
            current_match_id = str(((obj.get("match") or {}).get("matchId") or "")) or current_match_id
        if str(obj.get("type", "")).lower() == "ping":
            print("[PING] received")
            continue
        try:
            forward_message(obj, current_match_id)
            print(f"[FEED] {obj.get('type')} -> cloud (match={current_match_id or 'context pending'})")
        except Exception as exc:
            print(f"[CLOUD] delivery queued; {type(exc).__name__}: {exc}")


def run():
    validate_config()
    print("==============================================")
    print(" FIBA STATISTICS CLOUD — VENUE FEED AGENT")
    print("==============================================")
    print(f"FIBA TV Feed: {SERVER_IP}:{SERVER_PORT}")
    print(f"Cloud API: {API_URL}")
    print(f"Agent ID: {AGENT_ID}")
    print("Match/database identity: JSON matchId (TV Client IP is not used)")
    current_match_id = None
    while True:
        sock = None
        try:
            drain_spool()
            sock = socket.create_connection((SERVER_IP, SERVER_PORT), timeout=10)
            sock.settimeout(None)
            print("[CONNECTED] FIBA TV Feed")
            sock.sendall((json.dumps(SUBSCRIPTION, separators=(",", ":")) + "\n").encode("utf-8"))
            print("[SUBSCRIBED] st,se,ac,mi,te,of,su,box,pbp,cs,sd,sc")
            buffer = ""
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError("FIBA TV Feed closed connection")
                buffer += chunk.decode("utf-8", errors="strict")
                buffer, current_match_id = process_buffer(buffer, current_match_id)
        except KeyboardInterrupt:
            print("\n[STOPPED]")
            break
        except Exception as exc:
            print(f"[FIBA CONNECTION] {exc}; reconnecting in {RECONNECT_SECONDS}s")
            time.sleep(RECONNECT_SECONDS)
        finally:
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass


if __name__ == "__main__":
    run()
