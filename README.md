# FIBA Statistics Cloud Platform — initial development scaffold

Standalone application. It does not import or modify HATTRICK Basketball Manager.

## Architecture
- `agent/`: Windows-side Python service. It preserves the FIBA TCP subscription and forwards each received JSON message to the cloud API. A small local JSONL spool is used **only as a retry queue** while the cloud is unreachable; the cloud database is the system of record.
- `backend/`: FastAPI ingestion API and PostgreSQL persistence/normalization.
- `web/`: Next.js dashboard starter that reads the cloud API.
- `sample-data/original_fiba_receiver_reference.py`: untouched copy of the supplied receiver for reference.

## Start the cloud backend
1. Copy `.env.example` to `.env` and set a long random `AGENT_API_KEY`.
2. `docker compose up --build`
3. API health: `http://localhost:8000/health`
4. API docs: `http://localhost:8000/docs`

For hosted deployment, provision PostgreSQL and set `DATABASE_URL` to its TLS-enabled connection string. Do not expose PostgreSQL directly to the venue PC; only the HTTPS API should be reachable.

## Start the web dashboard
```bash
cd web
npm install
npm run dev
```
Set `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000` in `web/.env.local`.

## Configure the venue agent
```powershell
cd agent
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:FIBA_TV_HOST='172.16.15.115'
$env:FIBA_TV_PORT='7677'
$env:FIBA_CLOUD_API_URL='https://YOUR-CLOUD-DOMAIN/api/v1/ingest'
$env:FIBA_AGENT_API_KEY='YOUR-AGENT-API-KEY'
py fiba_cloud_agent.py
```
The venue PC must be able to reach the FIBA TV Feed on its venue LAN and the cloud API over HTTPS. The agent uses one FIBA TCP connection and performs both jobs from that same stream: it permanently archives received messages under `agent/live-data/raw/` and `agent/live-data/latest/latest_by_type.json`, while forwarding them to the cloud database. The separate `live-data` archive is not the retry spool. Keep the agent running as a Windows service for unattended operation; service installation is a later deployment step.

## Data mapping notes
The supplied sample confirms these feed types and fields:
- `matchInformation`: competition, venue, league, match metadata and `matchId`.
- `teams`: team details and player roster; player fields include `personId`, `pno`, `shirtNumber`, `starter`, `active`, `captain`.
- `officials`: commissioner, technical delegate, referee1–3, statisticians.
- `boxscore`: per-team totals and per-player statistics such as `sPoints`, `sTwoPointersMade`, `sThreePointersMade`, `sFreeThrowsMade`.
- `playbyplay`: action list with `actionNumber`, period, clock, action type, subtype and score fields.
- `schedule`: match list and home/away competitor flags.
- `standings`: standings records (the supplied snapshot's names and values were blank/zero, so this app preserves them and does not treat them as authoritative populated standings).

The agent attaches the latest received `matchId` as feed context because several FIBA feed messages (for example teams, officials and boxscore) do not include a match ID in their own payload. On a new match, the `matchInformation` feed changes that context. A non-live schedule snapshot does not clear an already identified active match.

## Current development status
This is the first working foundation, not a production deployment. Before live use, test the venue's real feed with cloud credentials, confirm FIBA's match switching behavior and event corrections, add database migrations, TLS/domain setup, backups, user roles, and Windows service packaging.

## Replay the supplied sample data
With the API running, set `FIBA_AGENT_API_KEY` to the same key used by the backend and run:
```bash
python scripts/replay_sample.py
```
This replays the actual supplied sample payloads in dependency order. It is safe to run more than once because raw payload hashes and FIBA event identifiers are deduplicated.

## Useful API routes
- `GET /api/v1/dashboard`
- `GET /api/v1/matches`
- `GET /api/v1/matches/{fibaMatchId}`
- `GET /api/v1/standings`
- `GET /api/v1/matches/{fibaMatchId}/top-scorers.json`
- `GET /api/v1/matches/{fibaMatchId}/player-stats.json`
- `GET /api/v1/matches/{fibaMatchId}/match-summary.json`
- `GET /api/v1/matches/{fibaMatchId}/team-stats.json`
- `GET /api/v1/matches/{fibaMatchId}/game-events.json`

## Known first-iteration boundaries
- FIBA's own standings payload is stored verbatim. In the supplied sample, standings team names and numeric values were blank/zero; the application does not invent official rankings. A provisional calculated table can be added after competition tie-break rules and pool/group metadata are confirmed.
- Starting five is read from each roster player's FIBA `starter` field.
- Officials are read only from the FIBA `officials` feed. Blank FIBA assignments remain blank; the app does not add placeholder people.
- Player points use FIBA `sPoints` as the authoritative total. Two-point and three-point score contributions are additionally calculated as made shots × 2 and × 3 for display/exports.
- The first dashboard polls the API every five seconds. WebSocket push and richer match detail pages are the next UI iteration.


## Live match outputs
The API stores the latest complete FIBA TV payload per match and feed type in `live_feed_snapshots`, while retaining the immutable raw-message audit log. The live output endpoints are calculated from the latest status and boxscore snapshots plus the match roster:
- `GET /api/v1/matches/{fibaMatchId}/live.json` — score, period, clock, possession, team fouls and timeouts.
- `GET /api/v1/matches/{fibaMatchId}/statistics.json` — player boxscore, shooting percentages and top scorers.
- `GET /api/v1/matches/{fibaMatchId}/outputs.json` — combined live match, player, team and recent play-by-play output.

The latest-feed table is created automatically by SQLAlchemy on backend startup for existing SQLite development databases. The raw feed log remains the source audit trail; calculated outputs are served from the database and are not separate local files in this iteration.


## Local-only dashboard (no FastAPI, PostgreSQL or cloud API)

The Next.js dashboard can read the venue PC's local FIBA recorder archive directly. The recorder writes `latest/latest_by_type.json`; the dashboard's server-side route reads that file and calculates the live team/player statistics and top scorers from the latest `status`, `teams`, `boxscore`, `matchInformation`, and `playbyplay` snapshots. The browser never accesses the PC filesystem directly.

1. Start the standalone recorder in one PowerShell window:
   ```powershell
   cd agent
   $env:FIBA_TV_HOST='172.16.15.115'
   $env:FIBA_TV_PORT='7677'
   $env:FIBA_LOCAL_DATA_DIR='D:\\fiba stat\\live-data'
   py fiba_live_recorder.py
   ```
   This script opens one FIBA TV TCP connection and saves JSON locally. It does not call the cloud API or change Ultra Scorer UDP.
2. In a second PowerShell window, open `web/` and copy `.env.local.example` to `.env.local`.
3. Set `FIBA_LOCAL_DATA_DIR=D:/fiba stat/live-data` in `web/.env.local` (same folder used by the recorder).
4. Run only the dashboard:
   ```powershell
   cd web
   npm install
   npm run dev
   ```
5. Open `http://localhost:3000`.

The dashboard polls the local snapshot every 3–5 seconds. No FastAPI process, PostgreSQL, Docker, API key, or cloud endpoint is required for this local mode. The existing cloud backend and cloud agent files are intentionally left unchanged. The local dashboard currently shows the latest snapshot per feed type; it is not a full historical raw-message browser. Ultra Scorer UDP integration is not changed.
