"""Replay the supplied sample feed messages into a running development API."""
import json, os, pathlib, urllib.request
BASE = os.getenv("FIBA_API_BASE_URL", "http://localhost:8000")
KEY = os.environ["FIBA_AGENT_API_KEY"]
ROOT = pathlib.Path(__file__).resolve().parents[1] / "sample-data" / "replay"
ORDER = ["04-match-information.json", "12-schedule.json", "05-teams-players.json",
         "06-officials.json", "08-boxscore.json", "09-play-by-play.json",
         "11-standings.json", "01-status.json"]
match_id = None
for filename in ORDER:
    message = json.loads((ROOT / filename).read_text(encoding="utf-8"))
    if message.get("type") == "matchInformation":
        match_id = str(message["match"]["matchId"])
    body = json.dumps({"message": message, "matchId": match_id, "agentId": "sample-replay"}).encode()
    req = urllib.request.Request(BASE + "/api/v1/ingest", data=body,
        headers={"Content-Type": "application/json", "X-Agent-API-Key": KEY}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as response:
        print(filename, response.status, response.read().decode())
