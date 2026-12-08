"use client";
import { useEffect, useState } from "react";
const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
type Counts = { tournaments:number; matches:number; teams:number; players:number; officials:number; rawMessages:number; activeMatches:number };
type Match = { matchId:string; matchNumber:string|null; matchName:string|null; status:string|null; homeTeamId:string|null; awayTeamId:string|null; homeTeam:string|null; awayTeam:string|null; homeScore:number|null; awayScore:number|null; clock:string|null; period:number|null; venue:string|null };
export default function Home() {
  const [counts,setCounts] = useState<Counts|null>(null);
  const [matches,setMatches] = useState<Match[]>([]);
  const [error,setError] = useState("");
  async function refresh() {
    try {
      const [a,b] = await Promise.all([fetch(`${API}/api/v1/dashboard`,{cache:"no-store"}),fetch(`${API}/api/v1/matches`,{cache:"no-store"})]);
      if(!a.ok || !b.ok) throw new Error("API unavailable");
      setCounts(await a.json()); setMatches(await b.json()); setError("");
    } catch { setError("Cloud API not connected. Start the backend and check NEXT_PUBLIC_API_BASE_URL."); }
  }
  useEffect(()=>{ refresh(); const timer=setInterval(refresh,5000); return ()=>clearInterval(timer); },[]);
  return <main className="shell">
    <header className="topbar"><div className="brand"><div className="mark">F</div><div><div className="eyebrow">LIVE SPORTS DATA PLATFORM</div><h1>FIBA Statistics <span>Cloud</span></h1></div></div><div className="connection"><i/> AUTO SYNC <small>5s refresh</small></div></header>
    <section className="hero"><div><div className="eyebrow">AUTOMATED MATCH INTELLIGENCE</div><h2>One feed. Every match.<br/><em>Every statistic.</em></h2><p>FIBA TV Client data flows into the cloud database automatically. No manual match, roster or officials entry.</p></div><div className="hero-art"><div className="court"><div className="center-circle"/><div className="hoop left"/><div className="hoop right"/><b>FIBA</b></div></div></section>
    {error && <div className="notice">{error}</div>}
    <section className="stats-grid">{([ ["Tournaments",counts?.tournaments], ["Matches",counts?.matches], ["Teams",counts?.teams], ["Players",counts?.players], ["Officials",counts?.officials], ["Raw feed messages",counts?.rawMessages] ] as [string,number|undefined][]).map(([label,value])=><article className="stat" key={label}><div>{label}</div><strong>{value ?? "—"}</strong><small>Cloud database</small></article>)}</section>
    <section className="section-head"><div><div className="eyebrow">FIBA FEED INGESTION</div><h3>Automatically detected matches</h3></div><span className="live-pill">● CLOUD DATA</span></section>
    <section className="match-list">{matches.length ? matches.map(m=><article className="match" key={m.matchId}><div className="match-meta"><span>MATCH {m.matchNumber || m.matchId}</span><span>{m.status || "FEED RECEIVED"}</span></div><div className="scoreline"><div><b>{m.homeTeam || "Home team pending"}</b><strong>{m.homeScore ?? "–"}</strong></div><label>VS</label><div><b>{m.awayTeam || "Away team pending"}</b><strong>{m.awayScore ?? "–"}</strong></div></div><footer><span>{m.matchName || "FIBA Match"}</span><span>{m.venue || "Venue from feed pending"}</span><span>{m.period ? `Q${m.period}` : ""} {m.clock || ""}</span></footer></article>) : <div className="empty"><div className="empty-icon">⌁</div><h4>Waiting for FIBA feed</h4><p>When the venue agent connects, matches, teams, players and officials will appear here automatically.</p></div>}</section>
    <footer className="foot">FIBA STATISTICS CLOUD <span>Independent platform · Cloud-first storage</span></footer>
  </main>;
}
