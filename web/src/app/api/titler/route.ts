import { NextResponse } from "next/server";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Row = Record<string, any>;
const readJson = (file: string): Row | null => {
  try {
    if (!existsSync(file)) return null;
    const value = JSON.parse(readFileSync(file, "utf8"));
    return value && typeof value === "object" && !Array.isArray(value) ? value : null;
  } catch { return null; }
};
const asText = (value: unknown, fallback = "") => value === undefined || value === null ? fallback : String(value);
const asNumber = (value: unknown) => {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
};
const first = (...values: unknown[]) => values.find(v => v !== undefined && v !== null && v !== "");

function findDataDir() {
  const configured = process.env.FIBA_LOCAL_DATA_DIR?.trim();
  const dirs = configured ? [path.resolve(configured)] : [
    path.resolve(process.cwd(), "../scripts/live-data"),
    path.resolve(process.cwd(), "scripts/live-data"),
    path.resolve(process.cwd(), "../../scripts/live-data"),
  ];
  return dirs.find(dir => existsSync(path.join(dir, "latest", "latest_by_type.json"))) || dirs[0];
}
function unwrap(value: any): Row {
  if (value?.data && typeof value.data === "object") return value.data;
  return value && typeof value === "object" ? value : {};
}
function formatClock(value: unknown) {
  if (value === undefined || value === null || value === "") return "";
  const raw = String(value);
  if (/^\d{1,2}:\d{2}(?::\d{2})?$/.test(raw)) return raw;
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds < 0) return raw;
  const whole = Math.floor(seconds);
  return String(Math.floor(whole / 60)).padStart(2, "0") + ":" + String(whole % 60).padStart(2, "0");
}
function periodLabel(value: unknown) {
  const n = Number(value);
  if (n >= 1 && n <= 4) return ["", "1ST", "2ND", "3RD", "4TH"][n];
  if (n > 4) return "OT" + (n - 4);
  return asText(value);
}

export async function GET() {
  const dataDir = findDataDir();
  const latest = readJson(path.join(dataDir, "latest", "latest_by_type.json"));
  if (!latest) return NextResponse.json({ connected: false, error: "FIBA latest JSON not found", source: "fiba-local-recorder" }, { status: 503, headers: { "Cache-Control": "no-store" } });

  const byType: Row = {};
  for (const [key, value] of Object.entries(latest)) byType[key] = unwrap(value);
  const info = byType.matchInformation || {};
  const match = info.match || {};
  const status = byType.status || {};
  const teams = Array.isArray(byType.teams?.teams) ? byType.teams.teams : [];
  const boxTeams = Array.isArray(byType.boxscore?.teams) ? byType.boxscore.teams : [];
  const scoreRows = Array.isArray(status.scores) ? status.scores : [];

  const team = (number: number) => teams.find((x: Row) => asNumber(x.teamNumber) === number) || {};
  const box = (number: number) => boxTeams.find((x: Row) => asNumber(x.teamNumber) === number) || {};
  const score = (number: number) => scoreRows.find((x: Row) => asNumber(x.teamNumber) === number) || {};
  const detail = (number: number) => team(number).detail || {};
  const totals = (number: number) => box(number).total || {};
  const teamName = (number: number) => asText(first(detail(number).teamName, detail(number).teamNickname), number === 1 ? "HOME" : "AWAY");
  const teamScore = (number: number) => first(score(number).score, totals(number).team?.sPoints, 0);
  const foulCount = (number: number) => asNumber(first(score(number).teamFouls, score(number).fouls, totals(number).team?.sFoulsPersonal, 0));
  const timeoutCount = (number: number) => asNumber(first(score(number).timeoutsRemaining, score(number).timeouts, 0));
  const clock = first(status.clock, status.gameClock, status.matchClock);
  const shotClock = first(status.shotClock, status.shotclock, status.secondsOnShotClock, status.shortClock);

  const payload = {
    connected: true,
    source: "FIBA Statistics Local",
    matchId: asText(first(match.matchId, Object.values(latest).map((x: any) => x?.matchId).find(Boolean)), "local-live"),
    matchNumber: asText(match.matchNumber),
    matchStatus: asText(first(status.status, match.matchStatus)),
    period: status.period?.current ?? status.period ?? null,
    periodLabel: periodLabel(status.period?.current ?? status.period),
    matchClock: formatClock(clock),
    shotClock: formatClock(shotClock),
    clockRunning: Boolean(first(status.clockRunning, status.isClockRunning, false)),
    home: {
      teamName: teamName(1), score: teamScore(1),
      fouls: foulCount(1), timeouts: timeoutCount(1),
      flag: first(detail(1).logo?.L1?.url, detail(1).logo?.M1?.url, ""),
      teamCode: asText(detail(1).teamCode),
    },
    away: {
      teamName: teamName(2), score: teamScore(2),
      fouls: foulCount(2), timeouts: timeoutCount(2),
      flag: first(detail(2).logo?.L1?.url, detail(2).logo?.M1?.url, ""),
      teamCode: asText(detail(2).teamCode),
    },
    updatedAt: new Date().toISOString(),
  };
  return NextResponse.json(payload, { headers: { "Cache-Control": "no-store, no-cache, must-revalidate" } });
}
