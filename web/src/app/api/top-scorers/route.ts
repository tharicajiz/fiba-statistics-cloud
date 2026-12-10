import { NextResponse } from "next/server";
import { GET as getLocalFibaData } from "../local-fiba-data/route";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// Flat JSON: each player's fields are top-level scalars for Titler Live 5.
export async function GET() {
  const response = await getLocalFibaData();
  const data = await response.json();

  if (!response.ok || !data.liveStats) {
    return NextResponse.json(
      { connected: false, title: "Top Scorers" },
      {
        status: response.status || 503,
        headers: { "Cache-Control": "no-store, no-cache, must-revalidate" },
      },
    );
  }

  const stats = data.liveStats;
  const players = Array.isArray(stats.playerStats) ? stats.playerStats : [];
  const topPlayers = players
    .filter((player: any) => Number(player.points ?? 0) > 0)
    .sort((a: any, b: any) => Number(b.points ?? 0) - Number(a.points ?? 0))
    .slice(0, 10);

  const output: Record<string, string | number | boolean> = {
    connected: true,
    title: "Top Scorers",
    matchId: stats.matchId ?? "",
    matchNumber: stats.matchNumber ?? "",
    playerCount: topPlayers.length,
    updatedAt: new Date().toISOString(),
  };

  for (let index = 0; index < 10; index += 1) {
    const player = topPlayers[index];
    const prefix = `player${index + 1}`;

    output[`${prefix}Rank`] = player ? index + 1 : "";
    output[`${prefix}Name`] = player
      ? player.player || (player.pno ? "Player " + player.pno : "Unknown Player")
      : "";
    output[`${prefix}Team`] = player?.team ?? "";
    output[`${prefix}ShirtNumber`] = player?.shirtNumber ?? "";
    output[`${prefix}Points`] = player?.points ?? "";
    output[`${prefix}Rebounds`] = player?.rebounds ?? "";
    output[`${prefix}Assists`] = player?.assists ?? "";
    output[`${prefix}TwoPoints`] = player?.twoPointers ?? "";
    output[`${prefix}ThreePoints`] = player?.threePointers ?? "";
    output[`${prefix}FreeThrows`] = player?.freeThrows ?? "";
  }

  return NextResponse.json(output, {
    headers: { "Cache-Control": "no-store, no-cache, must-revalidate" },
  });
}
