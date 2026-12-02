"""Local, read-only telemetry dashboard.

    python -m integrations.monitor.server --port 8780 --session-id pet:main

Browser: http://127.0.0.1:8780/

The server proxies GET /v1/telemetry from the sidecar; it never calls
/v1/decide, so the dashboard cannot change the mind state.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from .telemetry import LABELS, THRESHOLDS, alerts

DEFAULT_SIDECAR = "http://127.0.0.1:8765"
DEFAULT_TOKEN = Path.home() / ".dsh" / "chubbyfish" / "sidecar.token"


def load_token(path: str | Path = "") -> str:
    candidate = Path(path) if path else DEFAULT_TOKEN
    try:
        return candidate.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def fetch_telemetry(sidecar: str, session_id: str, personality: str,
                    token: str = "", timeout: float = 5.0) -> Dict[str, Any]:
    url = (sidecar.rstrip("/") + "/v1/telemetry?session_id="
           + urllib.parse.quote(session_id) + "&personality="
           + urllib.parse.quote(personality))
    headers = {"accept": "application/json"}
    if token:
        headers["authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


DASHBOARD = r"""<!doctype html>
<html lang="zh">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chubbyfish telemetry</title>
<style>
:root{color-scheme:dark}body{margin:0;background:#0b1220;color:#dbe7f3;font:14px/1.45 system-ui,Segoe UI,sans-serif}
header{padding:18px 22px;border-bottom:1px solid #1e3147;display:flex;gap:18px;align-items:baseline;flex-wrap:wrap}
h1{font-size:20px;margin:0}.muted{color:#8da4bd}.wrap{padding:16px 22px;display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px}
.card{background:#111d2e;border:1px solid #1e3147;border-radius:12px;padding:12px 14px}
.card h2{font-size:14px;margin:0 0 8px;color:#b9cce0}.chart{width:100%;height:190px;display:block}
.bad{color:#fb7185}.ok{color:#4ade80}.chip{display:inline-block;padding:2px 8px;border-radius:999px;background:#3b1622;color:#fecdd3;margin:2px 4px 2px 0;font-size:12px}
.kv{display:grid;grid-template-columns:auto 1fr;gap:3px 10px;font-size:12px}.kv b{font-weight:600;color:#c8d8ea}
#error{color:#fb7185;white-space:pre-wrap}
</style></head><body>
<header><h1>Chubbyfish · telemetry</h1><span id="session" class="muted"></span><span id="status" class="muted">connecting…</span><span id="alerts"></span></header>
<div class="wrap">
 <section class="card"><h2>affect · 情绪</h2><canvas id="affect" class="chart"></canvas><div id="affect-kv" class="kv"></div></section>
 <section class="card"><h2>body · 身体</h2><canvas id="body" class="chart"></canvas><div id="body-kv" class="kv"></div></section>
 <section class="card"><h2>relationship · 关系</h2><canvas id="relationship" class="chart"></canvas><div id="relationship-kv" class="kv"></div></section>
 <section class="card"><h2>last decision</h2><div id="last" class="kv"></div><h2 style="margin-top:12px">stability</h2><div id="stability" class="kv"></div></section>
</div>
<div class="wrap" style="padding-top:0"><section class="card" style="grid-column:1/-1"><div id="error"></div></section></div>
<script>
const MAX=120, series={affect:[],body:[],relationship:[]};
const defs={
 affect:[{k:'affect.valence',c:'#60a5fa',lo:-0.8,hi:0.8},{k:'affect.arousal',c:'#f472b6',lo:null,hi:0.85}],
 body:[{k:'body.energy',c:'#4ade80',lo:0.2,hi:null},{k:'body.sleep_debt',c:'#fbbf24',lo:null,hi:0.8},{k:'body.tension',c:'#fb7185',lo:null,hi:0.8}],
 relationship:[{k:'relationship.trust',c:'#22d3ee',lo:0.2,hi:null},{k:'relationship.affection',c:'#a78bfa',lo:0.1,hi:null},{k:'relationship.patience',c:'#34d399',lo:0.2,hi:null}]
};
function get(o,p){return p.split('.').reduce((a,k)=>a&&a[k],o)}
function draw(id,items,range){
 const min=(range&&range.min!==undefined)?range.min:0, max=(range&&range.max!==undefined)?range.max:1;
 const c=document.getElementById(id), dpr=devicePixelRatio||1, w=c.clientWidth, h=c.clientHeight;
 c.width=w*dpr;c.height=h*dpr;const x=c.getContext('2d');x.setTransform(dpr,0,0,dpr,0,0);x.clearRect(0,0,w,h);
 const pts=series[id], y=v=>8+(1-(v-min)/(max-min))*(h-18);
 const t0=pts.length?Date.parse(pts[0].at):Date.now(), t1=pts.length?Date.parse(pts[pts.length-1].at):t0;
 const span=Math.max(1000,t1-t0), px=t=>Math.max(0,Math.min(w,(t-t0)/span*w));
 x.strokeStyle='#1e3147';x.lineWidth=1;for(let i=0;i<=4;i++){const yy=8+(h-18)*i/4;x.beginPath();x.moveTo(0,yy);x.lineTo(w,yy);x.stroke()}
 for(const it of items){
  const lo=it.lo,hi=it.hi;
  x.setLineDash([4,4]);x.strokeStyle=it.c+'88';
  if(lo!==null){x.beginPath();x.moveTo(0,y(lo));x.lineTo(w,y(lo));x.stroke()}
  if(hi!==null){x.beginPath();x.moveTo(0,y(hi));x.lineTo(w,y(hi));x.stroke()}
  x.setLineDash([]);x.strokeStyle=it.c;x.lineWidth=2;x.beginPath();
  let prev=null;
  pts.forEach(row=>{const v=get(row,it.k);if(typeof v!=='number')return;const at=Date.parse(row.at)||t1;const xx=px(at),yy=y(Math.max(0,Math.min(1,v)));
   if(prev!==null && at-prev>10000){x.moveTo(xx,yy)}else if(prev===null){x.moveTo(xx,yy)}else{x.lineTo(xx,yy)}
   prev=at
  });
  x.stroke();
 }
}
function kv(id,obj,colors){const el=document.getElementById(id);el.innerHTML='';for(const [k,v] of Object.entries(obj)){const a=document.createElement('b');a.textContent=k;const b=document.createElement('span');b.textContent=v;const c=(colors&&colors[k])||'#c8d8ea';a.style.color=c;b.style.color=c;el.append(a,b)}}
async function tick(){
 try{
  const r=await fetch('/api/telemetry',{cache:'no-store'}); if(!r.ok)throw new Error('HTTP '+r.status+' '+await r.text());
  const s=await r.json();
  document.getElementById('session').textContent=s.session_id+' · '+s.personality+' · turn '+s.turn;
  document.getElementById('status').textContent='live · schema '+s.schema_version;document.getElementById('status').className='ok';
  for(const k of Object.keys(series)){series[k].push(s);if(series[k].length>MAX)series[k].shift()}
  draw('affect',defs.affect,{min:-1,max:1});draw('body',defs.body);draw('relationship',defs.relationship);
  const ab=s.affect_band||{}; const af=s.affect||{};
  kv('affect-kv',{'valence':get(s,'affect.valence'),'arousal':get(s,'affect.arousal'),'tension':get(s,'affect.tension'),'band':'V '+get(s,'affect.ref_valence')+' ± '+(ab.valence??'?')+' / A '+get(s,'affect.ref_arousal')+' ± '+(ab.arousal??'?')},{valence:'#60a5fa',arousal:'#f472b6',tension:'#94a3b8',band:'#8da4bd'});
  kv('body-kv',{'energy':get(s,'body.energy'),'sleep_debt':get(s,'body.sleep_debt'),'tension':get(s,'body.tension'),'asleep':get(s,'body.asleep')},{energy:'#4ade80',sleep_debt:'#fbbf24',tension:'#fb7185',asleep:'#94a3b8'});
  kv('relationship-kv',{'trust':get(s,'relationship.trust'),'affection':get(s,'relationship.affection'),'patience':get(s,'relationship.patience')},{trust:'#22d3ee',affection:'#a78bfa',patience:'#34d399'});
  const d=s.last_decision||{};kv('last',{'behavior':d.behavior||'-','scenario':d.scenario||'-','turn':d.turn});
  kv('stability',{'audit_at':get(s,'audit.last_at')||'-','hash':get(s,'audit.last_hash'),'mem_sessions':get(s,'memory.sessions'),'mem_rows':get(s,'memory.rows')});
  const a=await (await fetch('/api/alerts',{cache:'no-store'})).json();
  const box=document.getElementById('alerts');box.innerHTML='';for(const x of a){const e=document.createElement('span');e.className='chip';e.textContent=x.label+' '+x.value;box.append(e)}
  document.getElementById('error').textContent='';
 }catch(e){document.getElementById('status').textContent='offline';document.getElementById('status').className='bad';document.getElementById('error').textContent=String(e)}
}
setInterval(tick,2000);tick();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    sidecar = DEFAULT_SIDECAR
    session_id = "pet:main"
    personality = "chubby_ab"
    token = ""

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        self.send_header("cache-control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send(200, DASHBOARD.encode("utf-8"), "text/html; charset=utf-8")
            return
        if parsed.path == "/health":
            self._json(200, {"ok": True, "sidecar": self.sidecar,
                             "session_id": self.session_id})
            return
        if parsed.path == "/api/telemetry":
            query = parse_qs(parsed.query)
            session = (query.get("session_id") or [self.session_id])[0]
            personality = (query.get("personality") or [self.personality])[0]
            try:
                snapshot = fetch_telemetry(self.sidecar, session, personality, self.token)
            except (OSError, urllib.error.URLError, ValueError) as exc:
                self._json(502, {"error": str(exc)[:300]})
                return
            self._json(200, snapshot)
            return
        if parsed.path == "/api/alerts":
            try:
                snapshot = fetch_telemetry(self.sidecar, self.session_id,
                                           self.personality, self.token)
            except (OSError, urllib.error.URLError, ValueError) as exc:
                self._json(502, {"error": str(exc)[:300]})
                return
            self._json(200, alerts(snapshot))
            return
        self._json(404, {"error": "not found"})


def make_server(host: str, port: int, *, sidecar: str, session_id: str,
                personality: str, token: str):
    handler = type("BoundHandler", (Handler,), {
        "sidecar": sidecar,
        "session_id": session_id,
        "personality": personality,
        "token": token,
    })
    return ThreadingHTTPServer((host, port), handler)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="chubbyfish-monitor")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--sidecar", default=os.environ.get("CHUBBYFISH_ENDPOINT", DEFAULT_SIDECAR))
    parser.add_argument("--session-id", default="pet:main")
    parser.add_argument("--personality", default="chubby_ab")
    parser.add_argument("--token-file", default=str(DEFAULT_TOKEN))
    args = parser.parse_args(argv)
    token = load_token(args.token_file)
    server = make_server(args.host, args.port, sidecar=args.sidecar,
                         session_id=args.session_id, personality=args.personality,
                         token=token)
    print(json.dumps({"ok": True, "url": f"http://{args.host}:{args.port}/",
                      "sidecar": args.sidecar, "session_id": args.session_id},
                     ensure_ascii=False))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
