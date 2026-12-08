#!/usr/bin/env python3
"""
Standalone FIBA LiveStats TV Feed receiver.
Writes ONLY to this package's ./output folder.
It does not import or modify HATTRICK Basketball Manager.
"""

import json
import os
import socket
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
RAW_DIR = OUTPUT / "raw"
TABLE_DIR = OUTPUT / "tables"
LOG_DIR = OUTPUT / "logs"

SERVER_IP = os.getenv("FIBA_TV_HOST", "10.10.40.16")
SERVER_PORT = int(os.getenv("FIBA_TV_PORT", "7677"))
RECONNECT_SECONDS = 5

# Requested subscription abbreviations -> actual protocol message type -> filename.
FEEDS = {
    "st":  ("status", "01-status"),
    "se":  ("setup", "02-setup"),
    "ac":  ("action", "03-actions"),
    "mi":  ("matchInformation", "04-match-information"),
    "te":  ("teams", "05-teams-players"),
    "of":  ("officials", "06-officials"),
    "su":  ("summary", "07-summary"),
    "box": ("boxscore", "08-boxscore"),
    "pbp": ("playbyplay", "09-play-by-play"),
    "cs":  ("competitionStatistics", "10-competition-statistics"),
    "sd":  ("standings", "11-standings"),
    "sc":  ("schedule", "12-schedule"),
}
TYPE_TO_FILE = {actual.lower(): filename for _, (actual, filename) in FEEDS.items()}

SUBSCRIPTION = {
    "type": "parameters",
    "types": "st, se, ac, mi, te, of, su, box, pbp, cs, sd, sc"
}

def ensure_dirs():
    for folder in (RAW_DIR, TABLE_DIR, LOG_DIR):
        folder.mkdir(parents=True, exist_ok=True)

def atomic_json(path: Path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)

def safe_name(value):
    return str(value).replace("/", "_").replace("\\", "_").replace(" ", "_")

def discover_tables(value, path="$"):
    """
    Preserve actual field names and discover arrays of objects without
    assuming undocumented field names. Every array-of-object becomes a table.
    """
    found = []

    if isinstance(value, dict):
        for key, child in value.items():
            found.extend(discover_tables(child, f"{path}.{key}"))
    elif isinstance(value, list):
        if value and all(isinstance(item, dict) for item in value):
            columns = []
            seen = set()
            for item in value:
                for key in item.keys():
                    if key not in seen:
                        seen.add(key)
                        columns.append(key)
            found.append({
                "path": path,
                "columns": columns,
                "rows": value
            })
        else:
            for index, child in enumerate(value):
                if isinstance(child, (dict, list)):
                    found.extend(discover_tables(child, f"{path}[{index}]"))
    return found

def make_table_document(message):
    msg_type = str(message.get("type", "unknown"))
    tables = discover_tables(message)

    # If no array of objects exists, still expose the top-level fields as rows.
    if not tables:
        tables = [{
            "path": "$",
            "columns": ["field", "value"],
            "rows": [{"field": key, "value": value} for key, value in message.items()]
        }]

    return {
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "feedType": msg_type,
        "source": "FIBA TV Feed - actual received payload",
        "tableCount": len(tables),
        "tables": tables
    }

def save_message(message):
    if not isinstance(message, dict):
        return

    msg_type = str(message.get("type", "unknown"))
    key = msg_type.lower()
    stamp = datetime.now(timezone.utc).isoformat()

    # Keep every received JSON message for audit/debugging.
    with (RAW_DIR / "all-messages.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"receivedAtUtc": stamp, "message": message},
                           ensure_ascii=False) + "\n")

    if key == "ping":
        print("[PING] received")
        return

    if key == "parameters":
        atomic_json(RAW_DIR / "subscription-response.json", message)
        print("[PARAMETERS] subscription response saved")
        return

    filename = TYPE_TO_FILE.get(key, f"unmapped-{safe_name(msg_type)}")
    atomic_json(RAW_DIR / f"{filename}.json", message)

    table_doc = make_table_document(message)
    atomic_json(TABLE_DIR / f"{filename}.table.json", table_doc)

    print(f"[SAVED] type={msg_type} -> output/raw/{filename}.json")
    print(f"[TABLE] output/tables/{filename}.table.json "
          f"({table_doc['tableCount']} table(s))")

def process_buffer(buffer):
    decoder = json.JSONDecoder()
    while True:
        buffer = buffer.lstrip()
        if not buffer:
            return ""
        try:
            obj, end = decoder.raw_decode(buffer)
        except json.JSONDecodeError:
            return buffer
        buffer = buffer[end:]
        save_message(obj)

def run():
    ensure_dirs()
    print("==========================================")
    print(" FIBA TV FEED - OUTPUT ONLY RECEIVER")
    print("==========================================")
    print(f"Server: {SERVER_IP}:{SERVER_PORT}")
    print(f"Output: {OUTPUT}")
    print("Tournament Manager files are not accessed or modified.")

    while True:
        sock = None
        try:
            sock = socket.create_connection((SERVER_IP, SERVER_PORT), timeout=10)
            sock.settimeout(None)
            print("[CONNECTED] TV Feed server")

            request = json.dumps(SUBSCRIPTION, separators=(",", ":")) + "\n"
            sock.sendall(request.encode("utf-8"))
            print("[SUBSCRIBED] st,se,ac,mi,te,of,su,box,pbp,cs,sd,sc")

            buffer = ""
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError("TV Feed server closed connection")
                buffer += chunk.decode("utf-8", errors="strict")
                buffer = process_buffer(buffer)

        except KeyboardInterrupt:
            print("\n[STOPPED] User stopped receiver")
            break
        except Exception as exc:
            print(f"[CONNECTION] {exc}; retrying in {RECONNECT_SECONDS}s")
            time.sleep(RECONNECT_SECONDS)
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

if __name__ == "__main__":
    run()
