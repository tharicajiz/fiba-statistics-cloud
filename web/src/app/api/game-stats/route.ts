import { NextResponse } from "next/server";
import { GET as getLocalFibaData } from "../local-fiba-data/route";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Flat JSON: every value is a top-level scalar for Titler Live 5 field mapping.
export async function GET() {
  const response = await getLocalFibaData();
  const data = await response.json();

  if (!response.ok || !data.liveStats) {
    return NextResponse.json(
      { connected: false, title: "Game Stats" },
      {
        status: response.status || 503,
        headers: { "Cache-Control": "no-store, no-cache, must-revalidate" },
      },
    );
  }

  const stats = data.liveStats;
  const home = stats.home ?? {};
  const away = stats.away ?? {};

  return NextResponse.json(
    {
      connected: true,
      title: "Game Stats",
      matchId: stats.matchId ?? "",
      matchNumber: stats.matchNumber ?? "",
      homeTeam: home.team ?? "HOME",
      awayTeam: away.team ?? "AWAY",

      homeTwoPoints: home.twoPointers ?? "",
      awayTwoPoints: away.twoPointers ?? "",
      homeThreePoints: home.threePointers ?? "",
      awayThreePoints: away.threePointers ?? "",
      homeFreeThrows: home.freeThrows ?? "",
      awayFreeThrows: away.freeThrows ?? "",
      homeFieldGoals: home.fieldGoals ?? "",
      awayFieldGoals: away.fieldGoals ?? "",
      homeRebounds: home.rebounds ?? 0,
      awayRebounds: away.rebounds ?? 0,
      homeAssists: home.assists ?? 0,
      awayAssists: away.assists ?? 0,
      homeSteals: home.steals ?? 0,
      awaySteals: away.steals ?? 0,
      homeBlocks: home.blocks ?? 0,
      awayBlocks: away.blocks ?? 0,
      homeTurnovers: home.turnovers ?? 0,
      awayTurnovers: away.turnovers ?? 0,
      homeFastBreakPoints: home.fastBreakPoints ?? 0,
      awayFastBreakPoints: away.fastBreakPoints ?? 0,
      homePointsFromTurnovers: home.pointsFromTurnovers ?? 0,
      awayPointsFromTurnovers: away.pointsFromTurnovers ?? 0,
      homePersonalFouls: home.personalFouls ?? 0,
      awayPersonalFouls: away.personalFouls ?? 0,

      updatedAt: new Date().toISOString(),
    },
    { headers: { "Cache-Control": "no-store, no-cache, must-revalidate" } },
  );
}
