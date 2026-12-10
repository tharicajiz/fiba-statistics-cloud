import { NextResponse } from "next/server";
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import path from "node:path";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type AnyRecord = Record<string, any>;

function readObject(file: string): AnyRecord | null {
  try {
    if (!existsSync(file)) return null;
    const parsed = JSON.parse(readFileSync(file, "utf8"));
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export async function POST(request: Request) {
  let body: AnyRecord;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Invalid JSON request body" }, { status: 400 });
  }

  const matchId = String(body.matchId ?? "").trim();
  if (!/^[a-zA-Z0-9_-]+$/.test(matchId)) {
    return NextResponse.json({ error: "A valid matchId is required" }, { status: 400 });
  }

  const configured = process.env.FIBA_LOCAL_DATA_DIR?.trim();
  const dataDirs = configured
    ? [path.resolve(configured)]
    : [
        path.resolve(process.cwd(), "../scripts/live-data"),
        path.resolve(process.cwd(), "scripts/live-data"),
        path.resolve(process.cwd(), "../../scripts/live-data"),
      ];

  const dataDir = dataDirs.find((dir) => existsSync(path.join(dir, "latest", "latest_by_type.json")));
  if (!dataDir) {
    return NextResponse.json({ error: "Latest FIBA snapshot not found. Check FIBA_LOCAL_DATA_DIR and recorder." }, { status: 503 });
  }

  const latest = readObject(path.join(dataDir, "latest", "latest_by_type.json"));
  if (!latest || Object.keys(latest).length === 0) {
    return NextResponse.json({ error: "Latest FIBA snapshot is empty or invalid." }, { status: 503 });
  }

  const completedDir = path.join(dataDir, "completed-matches");
  const archiveFile = path.join(completedDir, matchId + ".json");
  const previous = readObject(archiveFile) ?? {};
  const now = new Date().toISOString();
  const feeds: AnyRecord = { ...(previous.feeds ?? {}) };
  const messages: AnyRecord[] = Array.isArray(previous.messages) ? [...previous.messages] : [];

  for (const [feedType, raw] of Object.entries(latest)) {
    const envelope = raw && typeof raw === "object" ? raw as AnyRecord : { data: raw };
    const message = envelope.data && typeof envelope.data === "object" ? envelope.data : envelope.message ?? envelope;
    const receivedAt = String(envelope.received_at ?? envelope.receivedAtUtc ?? now);
    feeds[feedType] = { received_at: receivedAt, data: message };
    messages.push({ received_at: now, type: feedType, data: message, manuallyFinalized: true });
  }

  const archive: AnyRecord = {
    ...previous,
    matchId,
    status: "COMPLETED",
    completionMethod: "MANUAL",
    completedAt: previous.completedAt ?? now,
    updatedAt: now,
    feeds,
    messages,
  };

  try {
    mkdirSync(completedDir, { recursive: true });
    const temporary = archiveFile + ".tmp";
    writeFileSync(temporary, JSON.stringify(archive, null, 2), "utf8");
    renameSync(temporary, archiveFile);
  } catch (error) {
    return NextResponse.json({ error: error instanceof Error ? error.message : "Unable to save match archive" }, { status: 500 });
  }

  return NextResponse.json({
    success: true,
    matchId,
    status: "COMPLETED",
    completionMethod: "MANUAL",
    completedAt: archive.completedAt,
    downloadUrl: `/api/local-fiba-data/completed/${encodeURIComponent(matchId)}`,
  }, { headers: { "Cache-Control": "no-store" } });
}
