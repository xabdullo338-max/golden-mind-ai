import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Activity, Bell, Bot, CandlestickChart, ChevronDown, CircleHelp, Command, Cpu, Gauge, LayoutDashboard, LogOut, Menu, Moon, Search, Settings, ShieldCheck, Sparkles, TrendingUp, Wallet, X, Zap } from "lucide-react";

type ApiState = { health?: any; bot?: any; intelligence?: any; portfolio?: any; risk?: any };
const API = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const money = (n: unknown) => typeof n === "number" ? n.toLocaleString("en-US", {style:"currency",currency:"USD",maximumFractionDigits:2}) : "—";
function App() {
  const [token,setToken]=useState(()=>sessionStorage.getItem("gmai_token")||"");
  const [username,setUsername]=useState(""); const [password,setPassword]=useState("");
  const [error,setError]=useState(""); const [busy,setBusy]=useState(false);
  const [data,setData]=useState<ApiState>({}); const [loading,setLoading]=useState(false);
  const [tab,setTab]=useState("Overview"); const [mobile,setMobile]=useState(false);
  const [lastSync,setLastSync]=useState("");\n  const apiOnline = data.health?.status === "ok";
  const nav=useMemo(()=>[{label:"Overview",icon:LayoutDashboard},{label:"AI Trading",icon:Bot},{label:"Market Analysis",icon:CandlestickChart},{label:"Strategies",icon:Cpu},{label:"Portfolio",icon:Wallet},{label:"Risk Management",icon:ShieldCheck},{label:"Trade History",icon:Activity},{label:"Settings",icon:Settings}],[]);
  async function request(path:string,auth=token) {
    const r=await fetch(`${API}${path}`,{headers:auth?{Authorization:`Bearer ${auth}`}:{}});
    const body=await r.json().catch(()=>({}));
    if(!r.ok) throw new Error(body.detail||`API error ${r.status}`);
    return body;
  }
  async function login(e:FormEvent) {
    e.preventDefault(); setBusy(true);setError("");
    try {
      const form=new URLSearchParams({username,password});
      const r=await fetch(`${API}/token`,{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body:form});
      const body=await r.json(); if(!r.ok) throw new Error(body.detail||"Login failed");
      sessionStorage.setItem("gmai_token",body.access_token);setToken(body.access_token);setPassword("");
    } catch(e:any){setError(e.message||"Ulanishda xatolik");} finally{setBusy(false);}
  }
  async function refresh() {
    if(!token)return;setLoading(true);setError("");
    const result:ApiState={};
    const endpoints:[keyof ApiState,string][]=[["health","/health"],["bot","/bot/status"],["intelligence","/market-intelligence"],["portfolio","/portfolio"],["risk","/risk/snapshot"]];
    const settled=await Promise.allSettled(endpoints.map(([,path])=>request(path)));
    settled.forEach((v,i)=>{if(v.status==="fulfilled")result[endpoints[i][0]]=v.value;else if(i===0)setError(v.reason?.message||"API bilan bog'lanib bo'lmadi");});
    setData(result);setLastSync(new Date().toLocaleTimeString());setLoading(false);
  }
  useEffect(()=>{if(token)refresh();},[token]);
  function logout(){sessionStorage.removeItem("gmai_token");setToken("");setData({});}
  if(!token) return <div className="login-shell"><div className="login-glow"/><div className="login-card"><div className="brand-mark"><Sparkles size={25}/></div><div className="eyebrow">INTELLIGENCE • DISCIPLINE • EXECUTION</div><h1>GOLDEN MIND <span>AI</span></h1><p className="muted">Savdo jarayonini bitta aqlli platformadan boshqaring.</p><form onSubmit={login}><label>Login<input value={username} onChange={e=>setUsername(e.target.value)} autoComplete="username" required placeholder="Username"/></label><label>Parol<input type="password" value={password} onChange={e=>setPassword(e.target.value)} autoComplete="current-password" required placeholder="Password"/></label>{error&&<div className="error">{error}</div>}<button className="primary wide" disabled={busy}>{busy?"Tekshirilmoqda…":"Platformaga kirish"} <span>↗</span></button></form><div className="login-foot"><ShieldCheck size={14}/> Himoyalangan ulanish · Binance Spot</div></div><div className="version">GOLDEN MIND AI <span>WEB PLATFORM / V1</span></div></div>;
  const markets=data.intelligence?.markets||[];
  const portfolio=data.portfolio||{};
  const bot=data.bot||{};
  return <div className="app-shell">
    <aside className={mobile?"sidebar open":"sidebar"}><div className="brand"><div className="brand-mark small"><Sparkles size={19}/></div><div><b>GOLDEN MIND</b><span>ARTIFICIAL INTELLIGENCE</span></div><button className="mobile-close" onClick={()=>setMobile(false)}><X/></button></div>
      <div className="workspace"><span className="tiny-label">WORKSPACE</span><div className="workspace-row"><div className="workspace-icon"><Command size={16}/></div><div><b>Personal desk</b><small>Binance Spot</small></div><ChevronDown size={15}/></div></div>
      <span className="tiny-label nav-label">MAIN MENU</span><nav>{nav.map(n=><button key={n.label} className={tab===n.label?"nav-item active":"nav-item"} onClick={()=>{setTab(n.label);setMobile(false);}}><n.icon size={18}/>{n.label}{n.label==="AI Trading"&&<i/>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="upgrade"><div className="upgrade-icon"><Zap size={17}/></div><b>AI Intelligence</b><p>Market opportunities are being scanned continuously.</p><span className="online-dot"/> Scanner status: connected</div><button className="nav-item"><CircleHelp size={18}/>Help & Support</button><button className="nav-item" onClick={logout}><LogOut size={18}/>Sign out</button><div className="profile"><div className="avatar">GM</div><div><b>Platform Admin</b><small>Administrator</small></div><Settings size={17}/></div></div>
    </aside>
    {mobile&&<div className="scrim" onClick={()=>setMobile(false)}/>}
    <main className="main"><header className="topbar"><div className="crumb"><button className="hamb" onClick={()=>setMobile(true)}><Menu/></button><span>Workspace</span><b>/</b><strong>{tab}</strong></div><div className="top-actions"><div className="search"><Search size={16}/><span>Search anything...</span><kbd>⌘ K</kbd></div><button className="icon-btn"><Bell size={18}/><i/></button><button className="icon-btn"><Moon size={18}/></button><div className="top-avatar">GM</div></div></header>
    <div className="content"><div className="welcome"><div><div className="eyebrow">TUESDAY, 15 DECEMBER 2026 <span className="live-pill"><i/> {apiOnline?"API CONNECTED":"API STATUS UNKNOWN"}</span></div><h1>{tab==="Overview"?"Welcome back, Admin":tab}</h1><p className="muted">{tab==="Overview"?"Your AI trading command center is ready. Here is your platform overview.":"Platform intelligence and account monitoring."}</p></div><button className="outline" onClick={refresh}>{loading?"Syncing…":"↻  Refresh data"}</button></div>
      {error&&<div className="notice"><ShieldCheck size={17}/><span>{error}. Ayrim ma'lumotlar ko'rsatilmayapti.</span></div>}
      <div className="status-strip"><div><span className="status-light"/><b>{bot.runner_active?"Worker active":"Worker inactive"}</b><small>{data.health?.bot_worker_enabled?"Dedicated worker flag enabled":"Dedicated worker flag disabled"}</small></div><div><span className="status-light gold"/><b>{bot.trading_mode||data.health?.trading_mode||"PAPER"}</b><small>Trading environment</small></div><div><span className="status-light"/><b>{bot.account_confirmed?"Reconciled":"Not reconciled"}</b><small>Broker account state</small></div><div><span className="status-light red"/><b>LIVE disabled</b><small>Real-money trading locked</small></div></div>
      <div className="section-head"><div><h2>Performance overview</h2><p>Account metrics from connected backend</p></div><span className="sync-label">Last sync: {lastSync||"—"}</span></div>
      <div className="metrics"><Metric icon={<Wallet/>} label="Total balance" value={money(portfolio.balances?.USDT)} note="USDT balance" tone="gold"/><Metric icon={<Activity/>} label="Today's P&L" value="—" note="Awaiting daily P&L endpoint" tone="green"/><Metric icon={<TrendingUp/>} label="Total P&L" value="—" note="Awaiting performance analytics" tone="blue"/><Metric icon={<Gauge/>} label="Active positions" value={portfolio.positions?Object.keys(portfolio.positions).length:"—"} note="Reconciled open positions" tone="purple"/></div>
      <div className="dashboard-grid"><section className="panel market-panel"><div className="panel-head"><div><h3>Market intelligence</h3><p>Binance Spot · USDT markets</p></div><span className="tag">AI SCANNER</span></div><div className="market-table"><div className="table-row table-header"><span>ASSET</span><span>PRICE</span><span>24H CHANGE</span><span>AI CONTEXT</span></div>{markets.slice(0,7).map((m:any)=><div className="table-row" key={m.symbol}><div className="asset"><div className="coin">{String(m.symbol||"??").replace("USDT","").slice(0,2)}</div><b>{m.symbol}</b></div><b>{money(m.price)}</b><span className={Number(m.return_24h_pct)>=0?"positive":"negative"}>{typeof m.return_24h_pct==="number"?m.return_24h_pct.toFixed(2)+"%":"—"}</span><span className="context">{m.context||m.signal||"WATCH"}</span></div>)}{markets.length===0&&<div className="empty">Market intelligence data is not available yet.</div>}</div></section>
      <section className="panel bot-panel"><div className="panel-head"><div><h3>AI Trading Core</h3><p>Autonomous strategy engine</p></div><div className="ai-orb"><Sparkles size={21}/></div></div><div className="core-visual"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="core"><Bot size={39}/></div></div><div className="core-status"><span className={bot.enabled?"status-light":"status-light gold"}/><b>{bot.enabled?"Strategy enabled":"Strategy paused"}</b></div><p className="core-caption">Execution controls remain locked until account isolation and safety checks are complete.</p><button className="outline wide" disabled>Trading controls locked for safety</button></section></div>
      <div className="bottom-grid"><section className="panel"><div className="panel-head"><div><h3>Risk monitor</h3><p>Current backend risk snapshot</p></div><ShieldCheck size={19} className="gold-text"/></div><div className="risk-list"><Risk label="Daily loss" value={data.risk?.daily_loss_pct!=null?data.risk.daily_loss_pct.toFixed(2)+"%":"—"}/><Risk label="Open positions" value={data.risk?.open_positions??"—"}/><Risk label="Risk per trade limit" value={data.risk?.limits?.risk_per_trade_pct!=null?data.risk.limits.risk_per_trade_pct+"%":"—"}/><Risk label="Daily loss limit" value={data.risk?.limits?.daily_loss_pct!=null?data.risk.limits.daily_loss_pct+"%":"—"}/></div></section><section className="panel"><div className="panel-head"><div><h3>System activity</h3><p>Platform health indicators</p></div><Activity size={19} className="gold-text"/></div><div className="activity-list"><ActivityRow title="Backend API" status={apiOnline?"Operational":"Unknown / unavailable"}/><ActivityRow title="Trading worker" status={bot.runner_active?"Running":data.health?.bot_worker_enabled?"Enabled, not running":"Disabled"}/><ActivityRow title="Emergency stop" status={data.health?.kill_switch===true?"Triggered":"Not triggered"}/><ActivityRow title="Live execution" status="Disabled by policy"/></div></section></div>
      <footer>© 2026 GOLDEN MIND AI <span>BUILT FOR DISCIPLINED INTELLIGENCE</span></footer>
    </div></main></div>;
}
function Metric({icon,label,value,note,tone}:{icon:any,label:string,value:string|number,note:string,tone:string}){return <div className="metric-card"><div className={"metric-icon "+tone}>{icon}</div><span>{label}</span><strong>{value}</strong><small>{note}</small></div>}
function Risk({label,value}:{label:string,value:string|number}){return <div className="risk-row"><span>{label}</span><b>{value}</b></div>}
function ActivityRow({title,status}:{title:string,status:string}){return <div className="activity-row"><span><i className="status-light"/> {title}</span><b>{status}</b></div>}
export default App;