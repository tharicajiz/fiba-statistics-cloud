import { NextResponse } from "next/server";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(_request: Request, context: { params: Promise<{ matchId: string }> }) {
  const { matchId } = await context.params;
  if (!/^[a-zA-Z0-9_-]+$/.test(matchId)) {
    return NextResponse.json({ error: "Invalid match ID" }, { status: 400 });
  }
  const configured = process.env.FIBA_LOCAL_DATA_DIR?.trim();
  const dataDirs = configured
    ? [path.resolve(configured)]
    : [
        path.resolve(process.cwd(), "../scripts/live-data"),
        path.resolve(process.cwd(), "scripts/live-data"),
        path.resolve(process.cwd(), "../../scripts/live-data"),
      ];
  for (const dir of dataDirs) {
    const file = path.join(dir, "completed-matches", matchId + ".json");
    if (!existsSync(file)) continue;
    try {
      const payload = JSON.parse(readFileSync(file, "utf8"));
      return new NextResponse(JSON.stringify(payload, null, 2), {
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Content-Disposition": `attachment; filename="fiba-match-${matchId}.json"`,
          "Cache-Control": "no-store",
        },
      });
    } catch {
      return NextResponse.json({ error: "Saved match archive is invalid JSON" }, { status: 500 });
    }
  }
  return NextResponse.json({ error: "Completed match archive not found" }, { status: 404 });
}
