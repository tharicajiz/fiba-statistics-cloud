#!/usr/bin/env python3
"""FIBA TV TCP receiver -> authenticated cloud ingestion agent.

Protocol subscription and JSON stream framing are retained from the supplied
output-only receiver. Cloud DB is the system of record. A local JSONL spool is
only a temporary retry queue and is drained after successful delivery.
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

SERVER_IP = os.getenv("FIBA_TV_HOST", "172.16.15.115")
SERVER_PORT = int(os.getenv("FIBA_TV_PORT", "7677"))
API_URL = os.getenv("FIBA_CLOUD_API_URL", "")
API_KEY = os.getenv("FIBA_AGENT_API_KEY", "")
AGENT_ID = os.getenv("FIBA_AGENT_ID", socket.gethostname())
RECONNECT_SECONDS = int(os.getenv("FIBA_RECONNECT_SECONDS", "5"))
SPOOL_PATH = Path(os.getenv("FIBA_SPOOL_PATH", "./spool/pending.jsonl"))
LOCAL_ARCHIVE_DIR = Path(os.getenv("FIBA_LOCAL_ARCHIVE_DIR", str(Path(__file__).resolve().parent / "live-data")))
LOCAL_RAW_DIR = LOCAL_ARCHIVE_DIR / "raw"
LOCAL_LATEST_DIR = LOCAL_ARCHIVE_DIR / "latest"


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
    if not API_KEY:
        raise SystemExit("FIBA_AGENT_API_KEY is required; do not run with an empty API key.")


def post_payload(envelope):
    body = json.dumps(envelope, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(API_URL, data=body, headers={
        "Content-Type": "application/json", "X-Agent-API-Key": API_KEY,
    }, method="POST")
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


def _atomic_write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def archive_local_message(envelope):
    """Keep a permanent local raw archive plus the latest payload per feed type."""
    LOCAL_RAW_DIR.mkdir(parents=True, exist_ok=True)
    LOCAL_LATEST_DIR.mkdir(parents=True, exist_ok=True)
    day = datetime.now().strftime("%Y%m%d")
    raw_path = LOCAL_RAW_DIR / f"fiba_live_{day}.jsonl"
    with raw_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(envelope, ensure_ascii=False) + "\\n")
        handle.flush()

    latest_path = LOCAL_LATEST_DIR / "latest_by_type.json"
    try:
        latest = json.loads(latest_path.read_text(encoding="utf-8")) if latest_path.exists() else {}
        if not isinstance(latest, dict):
            latest = {}
    except (OSError, json.JSONDecodeError):
        latest = {}
    feed_type = str((envelope.get("message") or {}).get("type") or "unknown")
    latest[feed_type] = envelope
    _atomic_write_json(latest_path, latest)


def forward_message(message, current_match_id):
    envelope = {
        "message": message,
        "matchId": current_match_id,
        "receivedAtUtc": datetime.now(timezone.utc).isoformat(),
        "agentId": AGENT_ID,
    }
    # Permanent local archive is independent of the temporary cloud retry spool.
    # A local disk error must not prevent the cloud delivery attempt.
    try:
        archive_local_message(envelope)
    except Exception as exc:
        print(f"[LOCAL ARCHIVE] write failed: {type(exc).__name__}: {exc}")

    # Persist to retry queue first, then attempt delivery. Queue is not the
    # primary database and is deleted as soon as the cloud acknowledges it.
    enqueue(envelope)
    drain_spool()


def _explicit_match_id(message):
    """Read a match ID only from an explicit matchId field, never from a schedule row."""
    if not isinstance(message, dict):
        return None
    direct = message.get("matchId")
    if direct not in (None, "", 0, "0"):
        return str(direct)
    match = message.get("match")
    if isinstance(match, dict) and match.get("matchId") not in (None, "", 0, "0"):
        return str(match["matchId"])
    for key in ("context", "currentMatch", "matchInformation"):
        nested = message.get(key)
        found = _explicit_match_id(nested) if isinstance(nested, dict) else None
        if found:
            return found
    return None


def _live_match_id_from_schedule(message):
    """Use schedule context only when exactly one match is explicitly live."""
    live_states = {"LIVE", "INPROGRESS", "IN_PROGRESS", "STARTED"}
    live = [
        str(item["matchId"])
        for item in message.get("matches", [])
        if isinstance(item, dict)
        and item.get("matchId") not in (None, "", 0, "0")
        and str(item.get("matchStatus", "")).replace("-", "_").replace(" ", "_").upper() in live_states
    ]
    return live[0] if len(live) == 1 else None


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
        feed_type = str(obj.get("type", "")).lower()
        if feed_type == "ping":
            print("[PING] received")
            continue

        explicit_id = _explicit_match_id(obj)
        if explicit_id:
            current_match_id = explicit_id
        elif feed_type == "schedule":
            # Never select an arbitrary scheduled match. Only adopt one unambiguous live row.
            scheduled_live_id = _live_match_id_from_schedule(obj)
            if scheduled_live_id:
                current_match_id = scheduled_live_id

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
    current_match_id = None
    while True:
        sock = None
        try:
            drain_spool()
            # A reconnect starts without assumed match context. The feed must identify
            # the active match again via matchInformation or an unambiguous live schedule.
            current_match_id = None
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
                try: sock.close()
                except OSError: pass

if __name__ == "__main__":
    run()
