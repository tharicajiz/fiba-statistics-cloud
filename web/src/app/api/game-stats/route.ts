import { NextResponse } from "next/server";
import { GET as getLocalFibaData } from "../local-fiba-data/route";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const response = await getLocalFibaData();
  const data = await response.json();
  if (!response.ok || !data.liveStats) {
    return NextResponse.json({ connected: false, title: "Game Stats", values: [] }, {
      status: response.status || 503,
      headers: { "Cache-Control": "no-store" },
    });
  }

  const stats = data.liveStats;
  const rows = [
    { title: "2 POINTS", home: stats.home?.twoPointers ?? null, away: stats.away?.twoPointers ?? null },
    { title: "3 POINTS", home: stats.home?.threePointers ?? null, away: stats.away?.threePointers ?? null },
    { title: "FREE THROWS", home: stats.home?.freeThrows ?? null, away: stats.away?.freeThrows ?? null },
    { title: "FIELD GOALS", home: stats.home?.fieldGoals ?? null, away: stats.away?.fieldGoals ?? null },
    { title: "REBOUNDS", home: stats.home?.rebounds ?? 0, away: stats.away?.rebounds ?? 0 },
    { title: "ASSISTS", home: stats.home?.assists ?? 0, away: stats.away?.assists ?? 0 },
    { title: "STEALS", home: stats.home?.steals ?? 0, away: stats.away?.steals ?? 0 },
    { title: "BLOCKS", home: stats.home?.blocks ?? 0, away: stats.away?.blocks ?? 0 },
    { title: "TURNOVERS", home: stats.home?.turnovers ?? 0, away: stats.away?.turnovers ?? 0 },
    { title: "FAST BREAK POINTS", home: stats.home?.fastBreakPoints ?? 0, away: stats.away?.fastBreakPoints ?? 0 },
    { title: "POINTS FROM TURNOVERS", home: stats.home?.pointsFromTurnovers ?? 0, away: stats.away?.pointsFromTurnovers ?? 0 },
    { title: "PERSONAL FOULS", home: stats.home?.personalFouls ?? 0, away: stats.away?.personalFouls ?? 0 },
  ];

  return NextResponse.json({
    connected: true,
    matchId: stats.matchId,
    matchNumber: stats.matchNumber,
    homeTeam: stats.home?.team ?? "HOME",
    awayTeam: stats.away?.team ?? "AWAY",
    title: "Game Stats",
    values: rows,
    updatedAt: new Date().toISOString(),
  }, { headers: { "Cache-Control": "no-store, no-cache, must-revalidate" } });
}
