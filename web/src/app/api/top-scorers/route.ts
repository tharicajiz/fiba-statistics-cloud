import { NextResponse } from "next/server";
import { GET as getLocalFibaData } from "../local-fiba-data/route";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET() {
  const response = await getLocalFibaData();
  const data = await response.json();
  if (!response.ok || !data.liveStats) {
    return NextResponse.json({ connected: false, title: "Top Scorers", values: [] }, {
      status: response.status || 503,
      headers: { "Cache-Control": "no-store" },
    });
  }

  const stats = data.liveStats;
  const players = Array.isArray(stats.playerStats) ? stats.playerStats : [];
  const values = players
    .filter((player: any) => Number(player.points ?? 0) > 0)
    .sort((a: any, b: any) => Number(b.points ?? 0) - Number(a.points ?? 0))
    .slice(0, 10)
    .map((player: any, index: number) => ({
      rank: index + 1,
      title: player.player || (player.pno ? "Player " + player.pno : "Unknown Player"),
      team: player.team,
      shirtNumber: player.shirtNumber,
      points: player.points,
      rebounds: player.rebounds,
      assists: player.assists,
      twoPoints: player.twoPointers,
      threePoints: player.threePointers,
      freeThrows: player.freeThrows,
    }));

  return NextResponse.json({
    connected: true,
    matchId: stats.matchId,
    matchNumber: stats.matchNumber,
    title: "Top Scorers",
    values,
    updatedAt: new Date().toISOString(),
  }, { headers: { "Cache-Control": "no-store, no-cache, must-revalidate" } });
}
