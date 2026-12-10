import { NextResponse } from "next/server";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type AnyRecord = Record<string, any>;
const number = (value: unknown) => {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
};
const pct = (made: unknown, attempted: unknown) =>
  number(attempted) ? Math.round((number(made) / number(attempted)) * 1000) / 10 : 0;
const text = (value: unknown): string | null =>
  value === undefined || value === null || value === "" ? null : String(value);
const readJson = (file: string): AnyRecord | null => {
  try {
    if (!existsSync(file)) return null;
    const value = JSON.parse(readFileSync(file, "utf8"));
    return value && typeof value === "object" && !Array.isArray(value) ? value : null;
  } catch {
    return null;
  }
};

function unwrap(value: any): { message: AnyRecord; matchId: string | null; receivedAt: string | null } {
  if (value?.message && typeof value.message === "object") {
    return {
      message: value.message,
      matchId: text(value.matchId),
      receivedAt: text(value.receivedAtUtc ?? value.received_at),
    };
  }
  if (value?.data && typeof value.data === "object") {
    return {
      message: value.data,
      matchId: text(value.matchId),
      receivedAt: text(value.received_at ?? value.receivedAtUtc),
    };
  }
  return { message: value && typeof value === "object" ? value : {}, matchId: null, receivedAt: null };
}

function buildResponse(latest: AnyRecord) {
  const feeds = Object.entries(latest).map(([feedType, raw], index) => {
    const envelope = unwrap(raw);
    return {
      id: index + 1,
      feedType,
      matchId: envelope.matchId || text(envelope.message.matchId) || text(envelope.message.match?.matchId),
      receivedAt: envelope.receivedAt,
      messageHash: "",
      payload: envelope.message,
    };
  });
  const byType: Record<string, AnyRecord> = {};
  for (const item of feeds) byType[item.feedType] = item.payload;

  const info = byType.matchInformation || {};
  const matchInfo = info.match || {};
  const status = byType.status || {};
  const teamsFeed = byType.teams || {};
  const boxscore = byType.boxscore || {};
  const schedule = byType.schedule || {};
  const teamRows = Array.isArray(teamsFeed.teams) ? teamsFeed.teams : [];
  const boxTeams = Array.isArray(boxscore.teams) ? boxscore.teams : [];
  const scoreRows = Array.isArray(status.scores) ? status.scores : [];
  const scheduleRows = Array.isArray(schedule.matches) ? schedule.matches : [];

  const teamByNumber = new Map<number, AnyRecord>();
  for (const row of teamRows) teamByNumber.set(number(row.teamNumber), row);
  const boxByNumber = new Map<number, AnyRecord>();
  for (const row of boxTeams) boxByNumber.set(number(row.teamNumber), row);
  const scoreByNumber = new Map<number, AnyRecord>();
  for (const row of scoreRows) scoreByNumber.set(number(row.teamNumber), row);

  const teamName = (teamNumber: number) => {
    const detail = teamByNumber.get(teamNumber)?.detail || {};
    return text(detail.teamName) || text(detail.teamNickname) || (teamNumber === 1 ? "Home team" : "Away team");
  };
  const teamDetail = (teamNumber: number) => teamByNumber.get(teamNumber)?.detail || {};
  const teamTotals = (teamNumber: number) => boxByNumber.get(teamNumber)?.total || {};
  const teamScore = (teamNumber: number) => {
    const statusScore = scoreByNumber.get(teamNumber)?.score;
    const boxScore = teamTotals(teamNumber)?.team?.sPoints;
    return statusScore ?? boxScore ?? null;
  };

  const playerStats: AnyRecord[] = [];
  const teamStats: AnyRecord[] = [];
  for (const teamNumber of [1, 2]) {
    const rosterTeam = teamByNumber.get(teamNumber) || {};
    const detail = rosterTeam.detail || {};
    const roster = Array.isArray(rosterTeam.players) ? rosterTeam.players : [];
    const rosterByPno = new Map<string, AnyRecord>(roster.map((p: AnyRecord) => [String(p.pno ?? p.shirtNumber ?? ""), p] as [string, AnyRecord]));
    const total = teamTotals(teamNumber);
    const totals = total.team || {};
    const stats = Array.isArray(total.players) ? total.players : [];
    for (const stat of stats) {
      const person = rosterByPno.get(String(stat.pno ?? "")) || {};
      const twoMade = number(stat.sTwoPointersMade), twoAttempted = number(stat.sTwoPointersAttempted);
      const threeMade = number(stat.sThreePointersMade), threeAttempted = number(stat.sThreePointersAttempted);
      const ftMade = number(stat.sFreeThrowsMade), ftAttempted = number(stat.sFreeThrowsAttempted);
      const fgMade = number(stat.sFieldGoalsMade), fgAttempted = number(stat.sFieldGoalsAttempted);
      playerStats.push({
        teamNumber,
        teamId: text(detail.teamId),
        team: teamName(teamNumber),
        playerId: text(person.personId),
        player: [person.firstName, person.familyName].filter(Boolean).join(" ") || null,
        shirtNumber: text(person.shirtNumber ?? person.pno),
        position: text(person.playingPosition),
        starter: Boolean(person.starter),
        pno: stat.pno ?? null,
        points: number(stat.sPoints),
        twoPointers: { made: twoMade, attempted: twoAttempted, percentage: pct(twoMade, twoAttempted) },
        threePointers: { made: threeMade, attempted: threeAttempted, percentage: pct(threeMade, threeAttempted) },
        freeThrows: { made: ftMade, attempted: ftAttempted, percentage: pct(ftMade, ftAttempted) },
        fieldGoals: { made: fgMade, attempted: fgAttempted, percentage: pct(fgMade, fgAttempted) },
        rebounds: number(stat.sReboundsTotal),
        offensiveRebounds: number(stat.sReboundsOffensive),
        defensiveRebounds: number(stat.sReboundsDefensive),
        assists: number(stat.sAssists),
        steals: number(stat.sSteals),
        blocks: number(stat.sBlocks),
        turnovers: number(stat.sTurnovers),
        personalFouls: number(stat.sFoulsPersonal),
        minutes: number(stat.sMinutes),
        efficiency: number(stat.sEfficiency),
        plusMinus: number(stat.sPlusMinusPoints),
        raw: stat,
      });
    }
    const twoMade = number(totals.sTwoPointersMade), twoAttempted = number(totals.sTwoPointersAttempted);
    const threeMade = number(totals.sThreePointersMade), threeAttempted = number(totals.sThreePointersAttempted);
    const ftMade = number(totals.sFreeThrowsMade), ftAttempted = number(totals.sFreeThrowsAttempted);
    teamStats.push({
      teamNumber, teamId: text(detail.teamId), team: teamName(teamNumber), score: teamScore(teamNumber),
      teamCode: text(detail.teamCode), logoUrl: detail.logo?.L1?.url || detail.logo?.M1?.url || null,
      twoPointers: { made: twoMade, attempted: twoAttempted, percentage: pct(twoMade, twoAttempted) },
      threePointers: { made: threeMade, attempted: threeAttempted, percentage: pct(threeMade, threeAttempted) },
      freeThrows: { made: ftMade, attempted: ftAttempted, percentage: pct(ftMade, ftAttempted) },
      fieldGoals: { made: number(totals.sFieldGoalsMade), attempted: number(totals.sFieldGoalsAttempted), percentage: pct(totals.sFieldGoalsMade, totals.sFieldGoalsAttempted) },
      rebounds: number(totals.sReboundsTotal), assists: number(totals.sAssists), steals: number(totals.sSteals),
      blocks: number(totals.sBlocks), turnovers: number(totals.sTurnovers),
      personalFouls: number(totals.sFoulsPersonal),
      fastBreakPoints: number(totals.sPointsFastBreak),
      pointsFromTurnovers: number(totals.sPointsFromTurnovers),
      fouls: number(scoreByNumber.get(teamNumber)?.teamFouls ?? scoreByNumber.get(teamNumber)?.fouls),
      timeouts: number(scoreByNumber.get(teamNumber)?.timeoutsRemaining),
    });
  }

  const matchId = text(matchInfo.matchId) || feeds.find((f) => f.matchId)?.matchId ||
    text(scheduleRows.find((m: AnyRecord) => ["LIVE", "INPROGRESS", "IN_PROGRESS", "STARTED"].includes(String(m.matchStatus || "").toUpperCase()))?.matchId) || "local-live";
  const home = teamStats[0];
  const away = teamStats[1];
  const match = [{
    matchId,
    matchNumber: text(matchInfo.matchNumber),
    matchName: text(matchInfo.matchName),
    status: text(status.status) || text(scheduleRows.find((m: AnyRecord) => String(m.matchId) === matchId)?.matchStatus),
    homeTeamId: home.teamId,
    awayTeamId: away.teamId,
    homeTeam: home.team,
    awayTeam: away.team,
    homeScore: home.score,
    awayScore: away.score,
    clock: text(status.clock),
    period: status.period?.current ?? null,
    venue: text(info.venue?.venueName),
  }];
  const rawFeeds = feeds
    .filter((f) => f.feedType !== "ping")
    .sort((a, b) => (b.receivedAt || "").localeCompare(a.receivedAt || ""));
  const filterTypes = rawFeeds.map((f) => ({ feedType: f.feedType, count: 1 }));
  return {
    source: "local-json",
    connected: feeds.length > 0,
    counts: {
      tournaments: info.competition?.competitionId ? 1 : 0,
      matches: match.length,
      teams: teamRows.length,
      players: teamRows.reduce((n: number, t: AnyRecord) => n + (Array.isArray(t.players) ? t.players.length : 0), 0),
      officials: byType.officials ? Object.keys(byType.officials).filter((k) => k !== "type").length : 0,
      rawMessages: rawFeeds.length,
      activeMatches: status.status ? 1 : 0,
    },
    matches: match,
    feeds: rawFeeds,
    feedTypes: filterTypes,
    liveStats: {
      matchId,
      matchNumber: text(matchInfo.matchNumber),
      status: text(status.status),
      period: status.period?.current ?? null,
      periodType: status.period?.type ?? null,
      clock: text(status.clock),
      clockRunning: Boolean(status.clockRunning),
      home,
      away,
      playerStats: playerStats.sort((a, b) => number(b.points) - number(a.points)),
      teamStats,
      topScorers: playerStats.slice().sort((a, b) => number(b.points) - number(a.points)).slice(0, 10),
      playByPlay: byType.playbyplay?.actions || [],
    },
  };
}

function readCompletedMatches(dataDir: string) {
  const folder = path.join(dataDir, "completed-matches");
  if (!existsSync(folder)) return [];
  return readdirSync(folder).filter((name) => name.endsWith(".json")).flatMap((name) => {
    const archive = readJson(path.join(folder, name));
    if (!archive || archive.status !== "COMPLETED") return [];
    const feeds = archive.feeds || {};
    const info = feeds.matchInformation?.data || {};
    const matchInfo = info.match || {};
    const status = feeds.status?.data || {};
    const teamsFeed = feeds.teams?.data || {};
    const boxscore = feeds.boxscore?.data || {};
    const teamRows = Array.isArray(teamsFeed.teams) ? teamsFeed.teams : [];
    const boxTeams = Array.isArray(boxscore.teams) ? boxscore.teams : [];
    const scoreRows = Array.isArray(status.scores) ? status.scores : [];
    const teamName = (n: number) => {
      const row = teamRows.find((item: AnyRecord) => number(item.teamNumber) === n) || {};
      return text(row.detail?.teamName) || text(row.detail?.teamNickname) || (n === 1 ? "Home team" : "Away team");
    };
    const score = (n: number) => {
      const row = scoreRows.find((item: AnyRecord) => number(item.teamNumber) === n) || {};
      const box = boxTeams.find((item: AnyRecord) => number(item.teamNumber) === n) || {};
      return row.score ?? box.total?.team?.sPoints ?? null;
    };
    return [{
      matchId: text(archive.matchId) || name.replace(/\\.json$/, ""),
      matchNumber: text(matchInfo.matchNumber),
      matchName: text(matchInfo.matchName),
      homeTeam: teamName(1), awayTeam: teamName(2),
      homeScore: score(1), awayScore: score(2),
      completedAt: text(archive.completedAt), completionMethod: text(archive.completionMethod) || "AUTO", updatedAt: text(archive.updatedAt),
      downloadUrl: `/api/local-fiba-data/completed/${encodeURIComponent(text(archive.matchId) || name.replace(/\\.json$/, ""))}`
    }];
  }).sort((a, b) => (b.completedAt || "").localeCompare(a.completedAt || ""));
}

export async function GET() {
  const configured = process.env.FIBA_LOCAL_DATA_DIR?.trim();
  // Support starting Next.js from either the repository root or /web.
  const dataDirs = configured
    ? [path.resolve(configured)]
    : [
        path.resolve(process.cwd(), "../scripts/live-data"),
        path.resolve(process.cwd(), "scripts/live-data"),
        path.resolve(process.cwd(), "../../scripts/live-data"),
      ];
  const candidates = dataDirs.map((dir) => path.join(dir, "latest", "latest_by_type.json"));
  const latestPath = candidates.find((file) => existsSync(file)) || candidates[0];
  const latest = readJson(latestPath);
  if (!latest) {
    return NextResponse.json({
      error: "Local FIBA snapshot not found. Checked all supported local paths.",
      expectedFile: latestPath,
      checkedFiles: candidates,
      cwd: process.cwd(),
      source: "local-json",
      connected: false,
      counts: null,
      matches: [],
      feeds: [],
      feedTypes: [],
      liveStats: null,
    }, { status: 503 });
  }
  const response = buildResponse(latest);
  return NextResponse.json({ ...response, completedMatches: readCompletedMatches(path.dirname(path.dirname(latestPath))) }, {
    headers: { "Cache-Control": "no-store, max-age=0" },
  });
}
