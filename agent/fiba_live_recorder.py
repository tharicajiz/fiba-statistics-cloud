#!/usr/bin/env python3
"""Local-only FIBA TV feed recorder. No cloud API, database, or credentials."""
import json
import os
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

SERVER_IP = os.getenv("FIBA_TV_HOST", "172.16.15.115")
SERVER_PORT = int(os.getenv("FIBA_TV_PORT", "7677"))
RECONNECT_SECONDS = int(os.getenv("FIBA_RECONNECT_SECONDS", "5"))
ARCHIVE_DIR = Path(os.getenv("FIBA_LOCAL_DATA_DIR", str(Path(__file__).resolve().parent / "live-data")))
RAW_DIR = ARCHIVE_DIR / "raw"
LATEST_DIR = ARCHIVE_DIR / "latest"
COMPLETED_DIR = ARCHIVE_DIR / "completed-matches"
SUBSCRIPTION = {"type": "parameters", "types": "st, se, ac, mi, te, of, su, box, pbp, cs, sd, sc"}


def atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def terminal_status(value) -> bool:
    """Recognize terminal match states without relying on numeric status codes."""
    terminal = {"FINISHED", "COMPLETED", "COMPLETE", "FINAL", "ENDED", "CLOSED"}
    if isinstance(value, dict):
        for key in ("matchStatus", "status", "state", "gameStatus"):
            raw = value.get(key)
            if isinstance(raw, str) and raw.strip().upper().replace("-", "_").replace(" ", "_") in terminal:
                return True
        nested = value.get("match")
        if isinstance(nested, dict) and terminal_status(nested):
            return True
        rows = value.get("matches")
        if isinstance(rows, list) and any(terminal_status(row) for row in rows if isinstance(row, dict)):
            return True
    return False


def update_match_archive(message: dict, match_id: str | None, received_at: str) -> None:
    if not match_id:
        return
    COMPLETED_DIR.mkdir(parents=True, exist_ok=True)
    archive_file = COMPLETED_DIR / (match_id + ".json")
    try:
        archive = json.loads(archive_file.read_text(encoding="utf-8")) if archive_file.exists() else {}
        if not isinstance(archive, dict):
            archive = {}
    except (OSError, json.JSONDecodeError):
        archive = {}
    feeds = archive.get("feeds")
    if not isinstance(feeds, dict):
        feeds = {}
    feed_type = str(message.get("type") or "unknown")
    feeds[feed_type] = {"received_at": received_at, "data": message}
    history = archive.get("messages")
    if not isinstance(history, list):
        history = []
    history.append({"received_at": received_at, "type": feed_type, "data": message})
    archive.update({"matchId": match_id, "updatedAt": received_at, "feeds": feeds, "messages": history})
    if terminal_status(message):
        archive["status"] = "COMPLETED"
        archive["completedAt"] = archive.get("completedAt") or received_at
    atomic_json(archive_file, archive)

def archive_message(message: dict, match_id: str | None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    envelope = {"received_at": now, "matchId": match_id, "data": message}
    update_match_archive(message, match_id, now)
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_DIR.mkdir(parents=True, exist_ok=True)
    raw_file = RAW_DIR / f"fiba_live_{datetime.now().strftime('%Y%m%d')}.jsonl"
    with raw_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(envelope, ensure_ascii=False) + "\n")
        handle.flush()
    latest_file = LATEST_DIR / "latest_by_type.json"
    try:
        latest = json.loads(latest_file.read_text(encoding="utf-8")) if latest_file.exists() else {}
        if not isinstance(latest, dict):
            latest = {}
    except (OSError, json.JSONDecodeError):
        latest = {}
    latest[str(message.get("type") or "unknown")] = envelope
    atomic_json(latest_file, latest)


def explicit_match_id(message: dict) -> str | None:
    direct = message.get("matchId")
    if direct not in (None, "", 0, "0"):
        return str(direct)
    match = message.get("match")
    if isinstance(match, dict) and match.get("matchId") not in (None, "", 0, "0"):
        return str(match["matchId"])
    return None


def live_id_from_schedule(message: dict) -> str | None:
    states = {"LIVE", "INPROGRESS", "IN_PROGRESS", "STARTED"}
    live = [
        str(row["matchId"])
        for row in message.get("matches", [])
        if isinstance(row, dict)
        and row.get("matchId") not in (None, "", 0, "0")
        and str(row.get("matchStatus", "")).replace("-", "_").replace(" ", "_").upper() in states
    ]
    return live[0] if len(live) == 1 else None


def process_buffer(buffer: str, current_match_id: str | None):
    decoder = json.JSONDecoder()
    while True:
        buffer = buffer.lstrip()
        if not buffer:
            return "", current_match_id
        try:
            message, end = decoder.raw_decode(buffer)
        except json.JSONDecodeError:
            return buffer, current_match_id
        buffer = buffer[end:]
        if not isinstance(message, dict):
            continue
        found = explicit_match_id(message)
        if found:
            current_match_id = found
        elif str(message.get("type", "")).lower() == "schedule":
            current_match_id = live_id_from_schedule(message) or current_match_id
        archive_message(message, current_match_id)
        print(f"SAVED: {message.get('type', 'unknown')} | match={current_match_id or 'pending'}")
    

def run():
    print("FIBA LOCAL JSON RECORDER")
    print(f"Feed: {SERVER_IP}:{SERVER_PORT}")
    print(f"Archive: {ARCHIVE_DIR.resolve()}")
    print("Mode: LOCAL ONLY — no API / database / cloud")
    while True:
        sock = None
        try:
            sock = socket.create_connection((SERVER_IP, SERVER_PORT), timeout=10)
            sock.settimeout(None)
            sock.sendall((json.dumps(SUBSCRIPTION, separators=(",", ":")) + "\n").encode("utf-8"))
            print("CONNECTED - Recording live JSON")
            buffer = ""
            current_match_id = None
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError("FIBA TV Feed closed the connection")
                buffer += chunk.decode("utf-8", errors="strict")
                buffer, current_match_id = process_buffer(buffer, current_match_id)
        except KeyboardInterrupt:
            print("\nSTOPPED")
            break
        except Exception as exc:
            print(f"CONNECTION ERROR: {exc}; retrying in {RECONNECT_SECONDS}s")
            time.sleep(RECONNECT_SECONDS)
        finally:
            if sock:
                try:
                    sock.close()
                except OSError:
                    pass


if __name__ == "__main__":
    run()
