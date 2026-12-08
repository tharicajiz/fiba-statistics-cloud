"use client";
import { useEffect, useMemo, useState } from "react";
const API = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";
type Counts = { tournaments:number; matches:number; teams:number; players:number; officials:number; rawMessages:number; activeMatches:number };
type Match = { matchId:string; matchNumber:string|null; matchName:string|null; status:string|null; homeTeamId:string|null; awayTeamId:string|null; homeTeam:string|null; awayTeam:string|null; homeScore:number|null; awayScore:number|null; clock:string|null; period:number|null; venue:string|null };
type Feed = { id:number; matchId:string|null; feedType:string; receivedAt:string|null; messageHash:string; payload:Record<string,unknown> };
type FeedType = { feedType:string; count:number };
export default function Home() {
  const [counts,setCounts] = useState<Counts|null>(null);
  const [matches,setMatches] = useState<Match[]>([]);
  const [feeds,setFeeds] = useState<Feed[]>([]);
  const [feedTypes,setFeedTypes] = useState<FeedType[]>([]);
  const [selected,setSelected] = useState<Feed|null>(null);
  const [filterType,setFilterType] = useState("");
  const [filterMatch,setFilterMatch] = useState("");
  const [liveMatchId,setLiveMatchId] = useState("");
  const [liveStats,setLiveStats] = useState<any>(null);
  const [liveError,setLiveError] = useState("");
  const [liveUpdated,setLiveUpdated] = useState<string|null>(null);
  const [error,setError] = useState("");
  const [loading,setLoading] = useState(false);
  async function refreshDashboard() {
    try {
      const [a,b] = await Promise.all([fetch(`${API}/api/v1/dashboard`,{cache:"no-store"}),fetch(`${API}/api/v1/matches`,{cache:"no-store"})]);
      if(!a.ok || !b.ok) throw new Error("API unavailable");
      setCounts(await a.json()); setMatches(await b.json()); setError("");
    } catch { setError("Cloud API not connected. Start the backend and check NEXT_PUBLIC_API_BASE_URL."); }
  }
  async function refreshFeeds() {
    setLoading(true);
    try {
      const params=new URLSearchParams({limit:"100"});
      if(filterType) params.set("feed_type",filterType);
      if(filterMatch) params.set("match_id",filterMatch);
      const [a,b]=await Promise.all([
        fetch(`${API}/api/v1/raw-feeds?${params}`,{cache:"no-store"}),
        fetch(`${API}/api/v1/raw-feeds/types`,{cache:"no-store"})
      ]);
      if(!a.ok || !b.ok) throw new Error("Raw feed API unavailable");
      const data=await a.json(); setFeeds(data.items||[]); setFeedTypes(await b.json());
      setSelected(current => current ? (data.items||[]).find((x:Feed)=>x.id===current.id)||null : (data.items||[])[0]||null);
    } catch { setError("Unable to load raw feed records. Check backend connection."); }
    finally { setLoading(false); }
  }
  useEffect(()=>{ refreshDashboard(); const timer=setInterval(refreshDashboard,5000); return ()=>clearInterval(timer); },[]);
  useEffect(()=>{ refreshFeeds(); const timer=setInterval(refreshFeeds,5000); return ()=>clearInterval(timer); },[filterType,filterMatch]);
  useEffect(()=>{
    if (!matches.length) return;
    if (!liveMatchId || !matches.some(m=>m.matchId===liveMatchId)) setLiveMatchId(matches[0].matchId);
  },[matches,liveMatchId]);
  useEffect(()=>{
    if (!liveMatchId) { setLiveStats(null); return; }
    let cancelled=false;
    async function refreshLiveStats(){
      try {
        const response=await fetch(API+"/api/v1/matches/"+encodeURIComponent(liveMatchId)+"/statistics.json",{cache:"no-store"});
        if(!response.ok) throw new Error(response.status===404?"No live statistics found for this match yet.":"Unable to load live statistics.");
        const data=await response.json();
        if(!cancelled){setLiveStats(data);setLiveError("");setLiveUpdated(new Date().toLocaleTimeString());}
      } catch(e) { if(!cancelled) setLiveError(e instanceof Error?e.message:"Live statistics unavailable."); }
    }
    refreshLiveStats();
    const timer=setInterval(refreshLiveStats,3000);
    return ()=>{cancelled=true;clearInterval(timer);};
  },[liveMatchId]);
  const getTeamTop=(teamNumber:number)=>{
    const rows=(liveStats?.playerStats||[]).filter((p:any)=>Number(p.teamNumber)===teamNumber && Number(p.points||0)>0);
    if(!rows.length) return [];
    const highest=Math.max(...rows.map((p:any)=>Number(p.points||0)));
    return rows.filter((p:any)=>Number(p.points||0)===highest);
  };
  const totalFiltered=useMemo(()=>feedTypes.filter(x=>!filterType||x.feedType===filterType).reduce((n,x)=>n+x.count,0),[feedTypes,filterType]);
  return <main className="shell">
    <header className="topbar"><div className="brand"><div className="mark">F</div><div><div className="eyebrow">LIVE SPORTS DATA PLATFORM</div><h1>FIBA Statistics <span>Cloud</span></h1></div></div><div className="connection"><i/> AUTO SYNC <small>5s refresh</small></div></header>
    <section className="hero"><div><div className="eyebrow">AUTOMATED MATCH INTELLIGENCE</div><h2>One feed. Every match.<br/><em>Every statistic.</em></h2><p>FIBA TV Client data flows into the database automatically. Browse the original incoming messages, live match data and statistics below.</p></div><div className="hero-art"><div className="court"><div className="center-circle"/><div className="hoop left"/><div className="hoop right"/><b>FIBA</b></div></div></section>
    {error && <div className="notice">{error}</div>}
    <section className="stats-grid">{([ ["Tournaments",counts?.tournaments], ["Matches",counts?.matches], ["Teams",counts?.teams], ["Players",counts?.players], ["Officials",counts?.officials], ["Raw feed messages",counts?.rawMessages] ] as [string,number|undefined][]).map(([label,value])=><article className="stat" key={label}><div>{label}</div><strong>{value ?? "—"}</strong><small>Database records</small></article>)}</section>
    <section className="section-head"><div><div className="eyebrow">FIBA FEED INGESTION</div><h3>Automatically detected matches</h3></div><span className="live-pill">● CLOUD DATA</span></section>
    <section className="match-list">{matches.length ? matches.map(m=><article className="match" key={m.matchId}><div className="match-meta"><span>MATCH {m.matchNumber || m.matchId}</span><span>{m.status || "FEED RECEIVED"}</span></div><div className="scoreline"><div><b>{m.homeTeam || "Home team pending"}</b><strong>{m.homeScore ?? "–"}</strong></div><label>VS</label><div><b>{m.awayTeam || "Away team pending"}</b><strong>{m.awayScore ?? "–"}</strong></div></div><footer><span>{m.matchName || "FIBA Match"}</span><span>{m.venue || "Venue from feed pending"}</span><span>{m.period ? `Q${m.period}` : ""} {m.clock || ""}</span></footer></article>) : <div className="empty"><div className="empty-icon">⌁</div><h4>Waiting for FIBA feed</h4><p>When the venue agent connects, matches, teams, players and officials will appear here automatically.</p></div>}</section>
    <section className="section-head live-stats-heading"><div><div className="eyebrow">LIVE PLAYER PERFORMANCE</div><h3>Live Match Top Scorers</h3><p className="section-sub">Team leaders with points and shooting accuracy, updated from the latest FIBA boxscore.</p></div><span className="live-pill">● LIVE · 3s SYNC</span></section>
    <section className="live-stats-panel">
      <div className="live-stats-toolbar">
        <label>SELECT MATCH<select value={liveMatchId} onChange={e=>setLiveMatchId(e.target.value)}><option value="">Choose a match</option>{matches.map(m=><option key={m.matchId} value={m.matchId}>{"Match "+(m.matchNumber||m.matchId)+" · "+(m.homeTeam||"Home")+" vs "+(m.awayTeam||"Away")}</option>)}</select></label>
        <span className="live-last-update">{liveUpdated?"Updated "+liveUpdated:"Waiting for live data"}</span>
      </div>
      {liveError && <div className="live-hint">{liveError} Confirm that the FIBA agent is connected and boxscore feed is arriving.</div>}
      <div className="top-scorer-grid">
        {[{number:1,label:"HOME TEAM",team:liveStats?.home},{number:2,label:"AWAY TEAM",team:liveStats?.away}].map(side=>{
          const leaders=getTeamTop(side.number);
          return <article className="top-scorer-card" key={side.number}>
            <div className="top-scorer-label">{side.label} · TOP SCORER</div>
            <h4>{side.team?.team||"Team data pending"}</h4>
            {leaders.length ? leaders.map((p:any)=><div className="scorer-profile" key={p.playerId||p.pno}>
              <div className="scorer-name-row"><b>{p.player||("Player "+(p.pno??""))}</b><strong className="scorer-jersey">#{p.shirtNumber||"—"}</strong></div>
              <div className="scorer-metrics">
                <div className="scorer-metric"><span>POINTS</span><b>{p.points??0}</b></div>
                <div className="scorer-metric"><span>2 POINTS</span><b>{p.twoPointers?.made??0}/{p.twoPointers?.attempted??0} <small>({Number(p.twoPointers?.percentage??0).toFixed(1).replace(/\.0$/,"")}%)</small></b></div>
                <div className="scorer-metric"><span>3 POINTS</span><b>{p.threePointers?.made??0}/{p.threePointers?.attempted??0} <small>({Number(p.threePointers?.percentage??0).toFixed(1).replace(/\.0$/,"")}%)</small></b></div>
              </div>
            </div>) : <div className="top-player-empty">Waiting for player boxscore data…</div>}
            <div className="team-score-footer">TEAM SCORE <b>{side.team?.score??"—"}</b></div>
          </article>;
        })}
      </div>
    </section>
    <section className="section-head game-stats-heading"><div><div className="eyebrow">LIVE TEAM PERFORMANCE</div><h3>Game Stats</h3><p className="section-sub">Live team comparison from the FIBA boxscore feed.</p></div><span className="live-pill">● LIVE · 3s SYNC</span></section>
    <section className="game-stats-board">
      <div className="game-stats-title">GAME STATS</div>
      <div className="game-stats-teams">
        {[liveStats?.home,liveStats?.away].map((team:any,index:number)=><div className={index===0?"game-team home":"game-team away"} key={index}>
          {team?.logoUrl ? <img className="game-team-flag" src={team.logoUrl} alt="" /> : <span className="game-team-flag fallback-flag">{team?.teamCode||"🏀"}</span>}
          <b>{team?.team|| (index===0?"HOME TEAM":"AWAY TEAM")}</b>
          <strong>{team?.score??"—"}</strong>
        </div>)}
      </div>
      <div className="game-stats-rows">
        {[
          {label:"2 POINTS",key:"twoPointers"},
          {label:"3 POINTS",key:"threePointers"},
          {label:"FREE THROWS",key:"freeThrows"}
        ].map(row=>{
          const home=liveStats?.home?.[row.key]||{};
          const away=liveStats?.away?.[row.key]||{};
          const pct=(v:any)=>Number(v.percentage??0).toFixed(1).replace(/\.0$/,"")+"%";
          return <div className="game-stat-row" key={row.key}>
            <div className="game-stat-value home-value"><b>{home.made??0}/{home.attempted??0}</b><span>{pct(home)}</span></div>
            <div className="game-stat-label">{row.label}</div>
            <div className="game-stat-value away-value"><span>{pct(away)}</span><b>{away.made??0}/{away.attempted??0}</b></div>
          </div>;
        })}
        <div className="game-stat-row summary-row"><div className="game-stat-value home-value"><b>{liveStats?.home?.fastBreakPoints??0}</b></div><div className="game-stat-label">FAST BREAK POINTS</div><div className="game-stat-value away-value"><b>{liveStats?.away?.fastBreakPoints??0}</b></div></div>
        <div className="game-stat-row summary-row"><div className="game-stat-value home-value"><b>{liveStats?.home?.pointsFromTurnovers??0}</b></div><div className="game-stat-label">POINTS FROM TURNOVERS</div><div className="game-stat-value away-value"><b>{liveStats?.away?.pointsFromTurnovers??0}</b></div></div>
      </div>
      {!liveStats && <div className="game-stats-wait">Waiting for live team statistics…</div>}
    </section>
    <section className="section-head starting-five-heading"><div><div className="eyebrow">LIVE TEAM LINEUPS</div><h3>Starting Five</h3><p className="section-sub">Confirmed starting players for both teams, sourced from the match roster.</p></div><span className="live-pill">● LIVE · 3s SYNC</span></section>
    <section className="starting-five-grid">
      {[{number:1,label:"HOME TEAM",team:liveStats?.home},{number:2,label:"AWAY TEAM",team:liveStats?.away}].map(side=>{
        const starters=(liveStats?.playerStats||[]).filter((p:any)=>Number(p.teamNumber)===side.number && p.starter);
        return <article className="starting-five-card" key={side.number}>
          <div className="starting-five-team">{side.team?.team||side.label}</div>
          {starters.length ? <ol className="starting-five-list">{starters.map((p:any,index:number)=><li key={p.playerId||p.pno||index}><span className="starting-five-number">#{p.shirtNumber??"—"}</span><b>{p.player||("Player "+(p.pno??""))}</b><span className="starting-five-position">{p.position||""}</span></li>)}</ol> : <div className="starting-five-empty">Starting lineup not supplied in the match roster yet.</div>}
          <div className="starting-five-count">{starters.length} / 5 STARTERS</div>
        </article>;
      })}
    </section>
    <section className="section-head raw-heading"><div><div className="eyebrow">DATABASE · ORIGINAL PAYLOADS</div><h3>Raw Feed Explorer</h3><p className="section-sub">Incoming FIBA TV Client messages stored in the database. Select a row to inspect its complete JSON.</p></div><span className="live-pill">{totalFiltered.toLocaleString()} RECORDS</span></section>
    <section className="feed-filters">
      <label>FEED TYPE<select value={filterType} onChange={e=>setFilterType(e.target.value)}><option value="">All feed types</option>{feedTypes.map(x=><option key={x.feedType} value={x.feedType}>{x.feedType} ({x.count})</option>)}</select></label>
      <label>MATCH ID<input value={filterMatch} onChange={e=>setFilterMatch(e.target.value)} placeholder="All matches"/></label>
      <button onClick={refreshFeeds} disabled={loading}>{loading?"Refreshing…":"↻ Refresh feeds"}</button>
    </section>
    <section className="feed-layout">
      <div className="feed-list"><div className="feed-list-head"><b>RECEIVED MESSAGES</b><span>{feeds.length} shown · newest first</span></div>
        {feeds.length ? feeds.map(f=><button className={selected?.id===f.id?"feed-row selected":"feed-row"} key={f.id} onClick={()=>setSelected(f)}><span className="feed-row-top"><b>{f.feedType}</b><small>#{f.id}</small></span><span className="feed-row-meta">Match {f.matchId||"Unassigned"}</span><span className="feed-row-meta">{f.receivedAt?new Date(f.receivedAt).toLocaleString():"Time unavailable"}</span></button>) : <div className="feed-empty">No raw messages match these filters yet.</div>}
      </div>
      <div className="json-panel"><div className="json-head"><div><b>{selected?.feedType||"JSON PAYLOAD"}</b><small>{selected? `MATCH ${selected.matchId||"UNASSIGNED"} · RECORD #${selected.id}`:"Choose a feed message to inspect"}</small></div><button disabled={!selected} onClick={()=>selected&&navigator.clipboard.writeText(JSON.stringify(selected.payload,null,2))}>Copy JSON</button></div>
        {selected?<pre className="json-view">{JSON.stringify(selected.payload,null,2)}</pre>:<div className="feed-empty json-empty">Raw JSON payload will appear here.</div>}
      </div>
    </section>
    <footer className="foot">FIBA STATISTICS CLOUD <span>Independent platform · Original feed archive</span></footer>
  </main>;
}
