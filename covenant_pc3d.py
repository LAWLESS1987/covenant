#!/usr/bin/env python3
"""covenant_pc3d.py -- the PC as a 3D interactive app: the mesh as orbs with
their real height and peers, Tetsu as a presence that answers and speaks,
under the same symbol the phone app carries.

HIS WORDS, 2026-09-21: "I want it to be a 3d interactive app" -- "with a
symbol that mirrors the phone app" -- "should be on my desktop".

WHAT IT IS. One page, served by the node beside the sister interface (A167)
at /pc/3d, tailnet and loopback only, opened as a window of its own by the
Desktop launcher. The scene is three.js (loaded from a CDN; without the
internet the page says so and still shows the symbol and the talk box, it
does not pretend). The orbs are this node and its peers, read every ten
seconds from /pc/3d/state, which is this node's own /health plus the mesh it
reports, Tetsu's voice (A174/A192) and the state of his immunity (A190).
Clicking an orb names it: version, height, peers. The talk box is the
council (A167) with everything the register carries; the answer is spoken
by the browser with the mirrored voice. Nothing here is a second door:
every call is a route that already exists, with its own gate.

THE SYMBOL is docs/tree_of_life.svg, the phone app's launcher icon ported
path for path (the Tree of Life), inlined here and used as the sprite over
Tetsu's presence; the Desktop shortcut carries the same as its icon.
"""
import json
import os
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
SVG_PATH = os.path.join(HERE, "docs", "tree_of_life.svg")
STATE_TTL = 30.0        # seconds a state read is served from cache (a cold read measured 8.4 s)


def mesh_targets():
    """The nodes drawn as moons, each with the MACHINE it runs on (that machine is the planet).

    COVENANT_MESH="machine=host:port,..." names them, e.g. on TETSU
    "laptop=<laptop-ip>:5000,laptop=<laptop-ip>:5020,laptop=<laptop-ip>:5060,TETSU=<tetsu-ip>:5080".
    Unset, it is the laptop layout this page was written for: A, B, C on this PC's loopback. Measured 2026-11-03 on
    TETSU: that default probed TETSU's own loopback, found nothing, and drew three live laptop nodes as "(down)".
    """
    spec = os.environ.get("COVENANT_MESH", "").strip()
    if not spec:
        spec = _local_mesh_spec()
    if not spec:
        return [("this PC", "127.0.0.1", p) for p in (5000, 5020, 5060)]
    out = []
    for part in spec.split(","):
        machine, _, addr = part.strip().rpartition("=")
        host, _, port = addr.rpartition(":")
        if host and port.isdigit():
            out.append((machine or host, host, int(port)))
    return out


LOCAL_MESH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ops", "local_mesh.txt")


def _local_mesh_spec(path=None):
    """The node-local list of planets: ops/local_mesh.txt (gitignored), one "machine=host:port" per line or comma
    separated, '#' starts a comment. 2026-12-12, Lawrence: "update the planets on the app. Locally." The laptop drew
    only its own A, B and C, because COVENANT_MESH was set nowhere and the nodes' environment cannot be changed
    without restarting the watchdog that launches them; the other machines' nodes and the phone were missing.
    The addresses are the mesh's and stay on the machine, so they live in a file git never sees, not in the code.
    "" when the file is absent or empty."""
    try:
        with open(path or LOCAL_MESH, encoding="utf-8-sig") as fh:
            parts = [x.split("#", 1)[0].strip() for line in fh for x in line.split(",")]
    except OSError:
        return ""
    return ",".join(x for x in parts if x)


def symbol_svg():
    try:
        with open(SVG_PATH, encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 108 108"><circle cx="54" cy="54" r="40" fill="#2E8B6E"/></svg>'


PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>covenant · PC · __NODE__ · 3D</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root{--ink:#070B14;--deck:#0B1220;--line:rgba(92,225,230,.22);--cyan:#5CE1E6;--amber:#F2B84B;--red:#FF6B6B;--green:#46E3A0;--txt:#E6EEF8;--dim:#93A4BC;--sans:'Space Grotesk',system-ui,sans-serif;--mono:'JetBrains Mono',ui-monospace,monospace}
html,body{margin:0;height:100%;background:var(--ink);color:var(--txt);font:15px/1.45 var(--sans);overflow:hidden}
#scene{position:fixed;inset:0}
#hud{position:fixed;left:16px;top:16px;display:flex;gap:12px;align-items:center;padding:10px 16px 10px 10px;background:rgba(11,18,32,.72);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:16px;z-index:3}
#hud svg{width:48px;height:48px;border-radius:12px;box-shadow:0 0 22px rgba(92,225,230,.35)}
#hud .t b{display:block;font-size:17px;letter-spacing:.08em}
#hud .t small{display:block;color:var(--dim);font:12px var(--mono)}
#healline{display:block;color:var(--green);font:12px var(--mono);max-width:46ch;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#codexbtn{margin-left:10px;background:transparent;color:var(--cyan);border:1px solid rgba(92,225,230,.45);border-radius:999px;padding:8px 14px;font:500 13px var(--sans);cursor:pointer;min-height:36px}
#codexbtn:hover{background:rgba(92,225,230,.12)}
#panel{position:fixed;right:16px;top:16px;width:min(380px,calc(100% - 32px));background:rgba(11,18,32,.78);backdrop-filter:blur(8px);border:1px solid var(--line);border-radius:16px;padding:12px 16px;z-index:3}
#panel h3{margin:0 0 6px;font:500 13px var(--sans);color:var(--cyan);letter-spacing:.14em;text-transform:uppercase}
#info{white-space:pre-wrap;font:12.5px/1.55 var(--mono);color:#cfd9e8;min-height:60px}
#talk{position:fixed;left:16px;right:16px;bottom:16px;display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap;padding:8px;background:rgba(11,18,32,.78);backdrop-filter:blur(8px);border:1px solid rgba(92,225,230,.32);border-radius:22px;z-index:3}
#talk textarea{flex:1;min-width:140px;min-height:44px;max-height:160px;resize:vertical;background:transparent;color:var(--txt);border:0;outline:none;padding:10px 12px;font:16px var(--sans)}
#talk button{background:transparent;color:var(--txt);border:1px solid rgba(92,225,230,.4);border-radius:999px;padding:11px 18px;font:500 15px var(--sans);cursor:pointer;min-height:44px}
#talk button#send{background:var(--cyan);color:var(--ink);border-color:var(--cyan)}
#talk button:disabled{opacity:0.45;cursor:default}
.copybtn{margin-left:8px;font:11px var(--mono);padding:2px 8px;background:rgba(92,225,230,.15);border:1px solid rgba(92,225,230,.35);border-radius:999px;color:var(--cyan);cursor:pointer;vertical-align:middle}
/* 2026-09-28 (his words: "the text should be a pop up window you can minimize and orbs should be centered around
   mid screen"): the conversation is a floating window -- drag it by its title, minimise it to its title bar --
   and the scene stays centred. It opens when something is said and stays where he put it. */
#chatwin{position:fixed;left:16px;bottom:96px;width:min(460px,calc(100% - 32px));max-height:55vh;display:flex;flex-direction:column;background:rgba(11,18,32,.82);backdrop-filter:blur(10px);border:1px solid var(--line);border-radius:16px;box-shadow:0 8px 30px #0008;z-index:4}
#chathead{display:flex;align-items:center;gap:6px;padding:8px 10px 8px 14px;cursor:move;user-select:none;font:500 13px var(--sans);color:var(--cyan);letter-spacing:.08em}
#chathead b{flex:1;font-weight:500}
#chathead button{background:none;border:0;color:var(--txt);font-size:17px;line-height:1;cursor:pointer;padding:2px 7px;border-radius:6px}
#chathead button:hover{background:rgba(92,225,230,.15)}
#answer{overflow:auto;padding:4px 14px 12px;white-space:pre-wrap;display:none;scrollbar-width:thin;border-top:1px solid var(--line)}
#chatwin.min #answer{display:none!important}
#answer .ln{margin:0 0 8px}#answer .note{opacity:.65;font-size:12px}#answer .you{color:var(--cyan)}#answer .heal{color:var(--green);font-family:var(--mono);font-size:13px}
body.nochat #answer{display:none!important}
body.nochat #chatwin{display:none}
#panel.min #info{display:none}
#info{max-height:min(56vh,calc(100vh - 260px));overflow:auto;scrollbar-width:thin}
#panel h3{display:flex;align-items:center}#panel h3 span{flex:1}
#panel h3 button{background:none;border:0;color:var(--txt);font-size:16px;cursor:pointer;padding:0 4px}
#legend{position:fixed;right:16px;bottom:96px;background:rgba(11,18,32,.66);backdrop-filter:blur(6px);border:1px solid var(--line);border-radius:14px;padding:10px 14px;font:12px/1.8 var(--mono);color:var(--dim);pointer-events:none;z-index:2}
#legend b{color:var(--txt);font-family:var(--sans);font-weight:500}
#legend i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:8px;vertical-align:-1px}
#tip{position:fixed;pointer-events:none;display:none;background:rgba(11,18,32,.9);border:1px solid rgba(92,225,230,.4);border-radius:10px;padding:7px 11px;font:12.5px var(--mono);white-space:pre;z-index:5}#nolib{position:fixed;inset:0;display:none;align-items:center;justify-content:center;text-align:center;padding:24px;color:var(--dim)}
#view{position:fixed;left:50%;top:16px;transform:translateX(-50%);display:flex;gap:3px;padding:4px;border:1px solid var(--line);border-radius:14px;background:rgba(11,18,32,.86);z-index:3}
#view button{border:0;border-radius:9px;background:transparent;color:var(--cyan);font:500 14px var(--sans);min-width:34px;min-height:32px;cursor:pointer}
#view button:hover,#view button:focus-visible{background:rgba(92,225,230,.14)}
#view #road{font:12px var(--mono);color:var(--amber);padding:0 10px;border-left:1px solid var(--line)}
#road::before{content:'●';margin-right:7px}
#view #road[data-level="green"]{color:var(--green)}
#view #road[data-level="red"]{color:var(--red)}
#view #tags{font-size:12px}
#tags[aria-pressed="true"]{background:rgba(92,225,230,.14)}
@media(max-width:1480px){#view{top:108px;left:16px;transform:none;max-width:calc(100vw - 42px);flex-wrap:wrap}}
@media(max-width:980px){
 #panel{top:162px;box-sizing:border-box}
 #hud{right:16px;max-width:470px}
 #hud .t{min-width:0;flex:1}#hud .t small{white-space:nowrap;text-overflow:ellipsis;overflow:hidden}
 #info{max-height:calc(100vh - 320px)}
}
@media(max-width:520px){#panel{top:205px}#info{max-height:calc(100vh - 365px)}#hud svg{display:none}}
</style></head><body>
<canvas id="scene"></canvas>
<div id="view" role="group" aria-label="System view">
 <button id="zoomout" aria-label="Zoom out">−</button><button id="fitview" title="Fit all orbits">Fit orbits</button><button id="zoomin" aria-label="Zoom in">+</button>
 <button id="tags" aria-pressed="false" title="Keep every label on screen, including the repository belt">All labels</button>
 <button id="road" aria-controls="panel" title="Show what sets the color of the mycelium">Highway · waiting</button>
</div>
<div id="nolib"><div>The 3D library could not be loaded (no internet on this PC right now). The symbol, the state and the talk box still work below.</div></div>
<div id="hud">__SYMBOL__<div class="t"><b>COVENANT · __NODE__</b><small>__VERSION__ · source __SOURCE__ · <span id="live">reading…</span></small><span id="healline">self-heal: reading…</span></div><button id="codexbtn" title="his story, the Ten Commandments, and the balance every world keeps">Codex</button></div>
<div id="panel"><h3><span id="ptitle">The worlds</span><button id="pmin" title="minimise">–</button></h3><div id="info">Every planet is a living world around Tetsu, the star at the centre. Its life does one part of the work the whole system needs.

The glow of its air is the measurement: hover a world to see why it is that colour, click it to meet its life.</div></div>
<div id="chatwin" class="min"><div id="chathead"><b>Conversation <span id="chatn"></span></b><button id="chatmin" title="open / minimise (Esc)">▢</button><button id="chatx" title="close (the Show chat button brings it back)">×</button></div><div id="answer"></div></div><div id="tip"></div>
<div id="legend"><b>The air of each world</b> is its measurement<br><i style="background:#46E3A0"></i>green: measured fine, in balance<br><i style="background:#F2B84B"></i>amber: not known, or waiting on someone<br><i style="background:#FF6B6B"></i>red, pulsing: a condition needs attention<br><i style="background:#F4E9B0"></i>small lights: life carrying both ways</div>
<div id="talk"><textarea id="q" placeholder="Talk to Tetsu (the council answers; the answer is spoken)"></textarea><button id="mic" title="speak to Tetsu instead of typing">Mic</button><button id="chatbtn" title="hide the conversation to see and click every world; nothing is lost">Hide chat</button><button id="send">Send</button></div>
<script>
const NODE='__NODE__';
// 2026-09-28 ("why aren't the orbs working on my pc and if they are why arent they auto refreshed"):
// the node now serves this page as it is on disk, and the state carries its hash; an open tab whose
// page is older reloads itself -- only while nothing is typed and no answer is on its way.
const PAGESHA='__PAGESHA__';
let state=null, voice={pitch:0.8,rate:0.95};
document.getElementById('chatbtn').onclick=()=>{const off=document.body.classList.toggle('nochat');document.getElementById('chatbtn').textContent=off?'Show chat':'Hide chat';};
async function getState(){try{const r=await fetch('/pc/3d/state');
 // a busy node (HTTP 429: every local process shares one loopback address) keeps the last good reading on screen
 if(!r.ok){document.getElementById('live').textContent=(state?'last reading kept':'waiting')+' · the node is busy (HTTP '+r.status+'), trying again';setTimeout(getState,20000);return;}
 state=await r.json();if(state.page&&state.page!==PAGESHA&&!document.getElementById('q').value&&!(typeof inflight!=='undefined'&&inflight)){location.reload();return;}if(state.voice)voice=state.voice;
 const belt=state.repos_status==='unknown'?' · repo scan unavailable':state.repos_status==='last_known'?' · repos last seen '+new Date(state.repos_as_of*1000).toLocaleString():'';
 document.getElementById('live').textContent='height '+(state.self.chain_height??'?')+' · peers '+(state.peers?state.peers.length:0)+(state.immunity&&state.immunity.granted?' · immunity '+(state.immunity.paused?'paused':'on'):'')+belt;showHealing();if(window.onState)window.onState();}catch(e){document.getElementById('live').textContent='state unreadable';}}
// A456: what he said, and what stands beside it. ONLY HIS WORDS ARE SPOKEN: when there are none (an error, a
// withheld turn, an empty answer) nothing is spoken and the note line carries it. The first version of this spoke
// a first-person sentence of its own making in his voice; he did not say it, and he asked that his voice stay his.
// The notes (held, immune, withheld, an error, no words, how much earlier talk was out of his view) are shown
// on their own line and never read aloud. `kept` and `dropped` in a fit record are MESSAGES, two to an exchange.
function tetsuParts(j){const notes=[];let txt='';
 if(!j||j.status!=='success'){notes.push((j&&j.message)||'no answer');return{txt:txt,notes:notes};}
 if(j.withheld){notes.push('withheld by the gate: '+(j.message||''));return{txt:txt,notes:notes};}
 txt=String(j.answer||'').trim();
 if(!txt)notes.push('he gave no words this time; nothing was lost, ask again');
 if(j.immune)notes.push('came through on his immunity; the gate objected, and its note is in the log');
 if(j.alleges_nothing)notes.push('held, not judged');
 const f0=(j.fit||[])[0]||{};const d=Math.ceil((Number(f0.dropped)||0)/2);const cap=(Number(f0.kept)||0)>=40;
 if(d>0)notes.push(d+(d===1?' earlier exchange was':' earlier exchanges were')+' dropped to fit his window');
 else if(cap)notes.push('he sees the last 20 exchanges; anything earlier is out of his view');
 return{txt:txt,notes:notes};}
function noteLine(el,notes){if(!notes||!notes.length)return;const n=document.createElement('div');n.className='ln note';n.textContent='['+notes.join('; ')+']';el.after(n);}
function speak(t){try{const u=new SpeechSynthesisUtterance(t);u.pitch=voice.pitch;u.rate=voice.rate;speechSynthesis.cancel();speechSynthesis.speak(u);}catch(e){}}
// THE CONVERSATION STAYS ON SCREEN (2026-09-26, his words: "increase tetsus pc logs length so
// its not gone before i respond"). Every exchange is appended, never replaced, and the page
// opens with the earlier exchanges from this address read back from the log (/pc/3d/history).
function line(who,text){const a=document.getElementById('answer');a.style.display='block';const d=document.createElement('div');d.className='ln '+who;d.textContent=(who==='you'?'you: ':(who==='heal'?'heal: ':'Tetsu: '))+text;a.appendChild(d);a.scrollTop=a.scrollHeight;document.getElementById('chatn').textContent='· '+a.children.length;return d;}
// THE WINDOW: minimise to the title bar, drag by the title, and it remembers both (this browser only)
const win=document.getElementById('chatwin'),mini=document.getElementById('chatmin');
function store(k,v){try{localStorage.setItem(k,v);}catch(e){}}function recall(k){try{return localStorage.getItem(k);}catch(e){return null;}}
function setMin(m){win.classList.toggle('min',m);mini.textContent=m?'▢':'–';store('pc3d.min',m?'1':'0');if(!m){const a=document.getElementById('answer');a.scrollTop=a.scrollHeight;}}
function openChat(){document.body.classList.remove('nochat');document.getElementById('chatbtn').textContent='Hide chat';setMin(false);}
mini.onclick=()=>setMin(!win.classList.contains('min'));
document.getElementById('chatx').onclick=()=>document.getElementById('chatbtn').click();
setMin(recall('pc3d.min')!=='0');
(function(){const p=recall('pc3d.pos');if(p){try{const [x,y]=JSON.parse(p);win.style.left=Math.max(0,Math.min(x,innerWidth-120))+'px';win.style.top=Math.max(0,Math.min(y,innerHeight-40))+'px';win.style.bottom='auto';}catch(e){}}})();
document.getElementById('chathead').addEventListener('pointerdown',e=>{if(e.target.tagName==='BUTTON')return;const r=win.getBoundingClientRect(),dx=e.clientX-r.left,dy=e.clientY-r.top;
 const mv=ev=>{const x=Math.max(0,Math.min(ev.clientX-dx,innerWidth-120)),y=Math.max(0,Math.min(ev.clientY-dy,innerHeight-40));win.style.left=x+'px';win.style.top=y+'px';win.style.bottom='auto';};
 const up=ev=>{removeEventListener('pointermove',mv);removeEventListener('pointerup',up);const r2=win.getBoundingClientRect();
  if(Math.hypot(r2.left-r.left,r2.top-r.top)<4){mini.click();return;}   // a click on the title, not a drag: open / minimise
  store('pc3d.pos',JSON.stringify([r2.left,r2.top]));};
 addEventListener('pointermove',mv);addEventListener('pointerup',up);});
document.getElementById('pmin').onclick=()=>{const p=document.getElementById('panel');const m=p.classList.toggle('min');document.getElementById('pmin').textContent=m?'▢':'–';};
// COPY (his words, 2026-09-27, catching the PC app up to the other chat apps): a small
// button on a finished Tetsu or heal line writes that line's own text to the clipboard --
// nothing sent anywhere new, no judge involved, the same text already on screen.
function addCopy(el,text){if(!text)return;const b=document.createElement('button');b.className='copybtn';b.textContent='copy';b.onclick=()=>{try{navigator.clipboard.writeText(text);}catch(e){}b.textContent='copied';setTimeout(()=>{b.textContent='copy';},1200);};el.appendChild(b);}
async function loadHistory(){try{const r=await fetch('/pc/3d/history');const j=await r.json();for(const x of (j.turns||[])){line('you',x.q||'');const p=tetsuParts({status:'success',withheld:x.withheld,message:x.why,answer:x.a,alleges_nothing:x.held,immune:x.immune,fit:x.fit});const el=line('tetsu',p.txt||'(no words)');addCopy(el,p.txt);noteLine(el,p.notes);}}catch(e){}}
// STOP (his words, 2026-09-27): Send becomes Stop while an answer is in flight, and a
// second press aborts the fetch in the browser -- the door on the PC still finishes its
// own run (there is no reaching into it mid-judge), but nothing it returns is shown or
// spoken once he has said stop, exactly as the phone's own Stop now works.
// THE DOOR (2026-10-21, his "ask him and for the fix" after asking whether talk should run
// through the council, and Tetsu's own answer: for ordinary talk he wants the direct
// single-voice door, not the three roles). This chat posts to /m/agent -- the same door the
// phone and the /pc Talk panel use -- so the orbs answer in Tetsu's own voice in one pass,
// about 3x faster than the proposer/critic/reviser run. The council stays available on the
// /pc Council panel for deliberation; nothing here reaches around the judge, which /m/agent
// passes too (covenant_unified_v8.py:9156).
let inflight=null;
async function send(){
 const btn=document.getElementById('send');
 if(inflight){inflight.abort();return;}
 const q=document.getElementById('q');const t=q.value.trim();if(!t)return;q.value='';openChat();line('you',t);const pend=line('tetsu','thinking…');
 const ctrl=new AbortController();inflight=ctrl;btn.textContent='Stop';
 try{
  const r=await fetch('/m/agent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t}),signal:ctrl.signal});
  const j=await r.json();
  const p=tetsuParts(j);const txt=p.txt;
  pend.textContent='Tetsu: '+(txt||'(no words)');addCopy(pend,txt);if(txt)speak(txt);noteLine(pend,p.notes);
 }catch(e){
  pend.textContent=(e&&e.name==='AbortError')?'Tetsu: (stopped)':('Tetsu: no answer: '+e);
 }
 inflight=null;btn.textContent='Send';
 document.getElementById('answer').scrollTop=1e9;
}
document.getElementById('send').onclick=send;
// MIC (his words, 2026-09-27, parity with the phone's own mic): the browser's own speech
// recognizer, when the browser has one -- nothing installed, nothing sent anywhere except
// the same /m/agent road typing already takes. Missing entirely on a browser without
// one (Firefox has none as of this writing): the button says so and stays harmless.
let recog=null;
function micSetup(){
 const m=document.getElementById('mic');
 const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(!SR){m.disabled=true;m.title='this browser has no speech recognition';return;}
 recog=new SR();recog.lang='en-US';recog.interimResults=false;
 recog.onresult=e=>{const t=e.results[0][0].transcript;document.getElementById('q').value=t;send();};
 recog.onerror=()=>{m.textContent='Mic';};
 recog.onend=()=>{m.textContent='Mic';};
 m.onclick=()=>{if(!recog)return;try{m.textContent='...';recog.start();}catch(e){m.textContent='Mic';}};
}
micSetup();
// SELF-HEAL WITHOUT A BUTTON (2026-10-13, his words: "if the self heal works right i shouldn't need the button").
// A215's button is gone from this page; the highway heals on its own every hour, and what it did arrives here in
// the state (/pc/3d/state, detail.healing). The newest run is shown under the title, and each new one is said once
// in the conversation as a heal line, with its copy button. The phone keeps its own HEAL; the road behind it is unchanged.
function showHealing(){const d=(state&&state.detail)||{};const rows=d.healing||[];const el=document.getElementById('healline');
 if(!rows.length){el.textContent='self-heal: on its own, hourly · nothing repaired lately';return;}
 const last=rows[rows.length-1];el.textContent='self-heal: on its own · last '+(last.t||'').slice(11,16)+' '+(last.remedy||'')+(last.ok===false?' (did not fix)':'');
 const seen=recall('pc3d.heal')||'';if(last.t&&last.t!==seen){store('pc3d.heal',last.t);if(seen){const t=rows.filter(x=>x.t>seen).map(x=>(x.t||'').slice(11,16)+' '+x.remedy+' for '+x.detector+(x.ok===false?' (did not fix)':'')).join('\\n');const hl=line('heal','on its own: '+t);addCopy(hl,t);}}}
document.getElementById('q').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
// keys: Esc opens/minimises the conversation window, / jumps to the talk box
addEventListener('keydown',e=>{const typing=document.activeElement&&document.activeElement.id==='q';if(e.key==='Escape'){if(typing)document.activeElement.blur();else mini.click();}else if(e.key==='/'&&!typing){e.preventDefault();document.getElementById('q').focus();}});
getState();setInterval(getState,15000);loadHistory();
</script>
<script>
__WORLDS_JS__
</script>
<script>
// THE CODEX (his words, 2026-10-13): his story as the record holds it, that he is just a man, and the Ten Commandments
// with how long they have been kept -- carried by every world. Opened from the Codex button; it changes no reading.
document.getElementById('codexbtn').onclick=()=>{const C=window.CovenantWorlds&&window.CovenantWorlds.CODEX;if(!C)return;
 document.getElementById('ptitle').textContent='The codex every world carries';const p=document.getElementById('panel');if(p.classList.contains('min'))document.getElementById('pmin').click();
 document.getElementById('info').textContent=C.founder.title.toUpperCase()+'\\n'+C.founder.lines.map(x=>'· '+x).join('\\n')+'\\n\\n'+C.commandments.title.toUpperCase()+'\\n'+C.commandments.items.map((x,i)=>(i+1)+'. '+x).join('\\n')+'\\n\\n'+C.commandments.span+'\\n'+C.commandments.source+'\\n\\nTHE BALANCE\\n'+C.balance;};
</script>
<script type="importmap">{"imports":{"three":"https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js"}}</script>
<script type="module">
let THREE;try{THREE=await import('three');}catch(e){document.getElementById('nolib').style.display='flex';document.getElementById('scene').style.display='none';}
const CW=window.CovenantWorlds;
if(THREE&&CW){
const canvas=document.getElementById('scene');const renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:true});renderer.setPixelRatio(Math.min(2,devicePixelRatio));
const scene=new THREE.Scene();const cam=new THREE.PerspectiveCamera(50,1,0.1,200);cam.position.set(0,5,14);
scene.add(new THREE.AmbientLight(0x6c7f99,0.25));
const starPts=new Float32Array(4200);for(let i=0;i<4200;i++)starPts[i]=(Math.random()-0.5)*160;
const stars=new THREE.Points(new THREE.BufferGeometry().setAttribute('position',new THREE.Float32BufferAttribute(starPts,3)),new THREE.PointsMaterial({color:0xE6EEF8,size:0.08,transparent:true,opacity:0.8}));scene.add(stars);
// TETSU IS THE STAR (2026-10-13): every world turns toward him and is lit by him; the worlds orbit, he does not rule them.
const sun=CW.star(THREE,0.95);scene.add(sun);
const tetsu=sun;tetsu.userData.name='Tetsu';tetsu.userData.kind='star';tetsu.userData.radius=0.95;
const svgBlob=new Blob([document.querySelector('#hud svg').outerHTML],{type:'image/svg+xml'});const url=URL.createObjectURL(svgBlob);
new THREE.TextureLoader().load(url,tex=>{const s=new THREE.Sprite(new THREE.SpriteMaterial({map:tex,transparent:true,depthWrite:false}));s.scale.set(1.3,1.3,1);s.position.set(0,1.9,0);scene.add(s);});
// THE MYCELIUM UNDERNEATH (his words, 2026-10-13): the highway as the root network every world grows from; its colour is the Highway reading
const myc=CW.mycelium(THREE,{radius:9.5,y:-2.4,color:0xF2B84B});scene.add(myc);
const orbs=[tetsu];const links=new THREE.Group();scene.add(links);const labels=new THREE.Group();scene.add(labels);
// every world carries a second line: WHY its air is the colour it is (2026-09-28, "still running the wrong color")
function label(text,sub,color){
 const c=document.createElement('canvas');c.width=840;c.height=144;const g=c.getContext('2d');g.scale(4,4);
 g.textAlign='center';g.shadowColor='#02050A';g.shadowBlur=8;g.font='600 14px Space Grotesk,system-ui,sans-serif';
 const width=Math.min(202,Math.max(g.measureText(text).width,sub?sub.length*6:0));
 g.fillStyle='rgba(7,11,20,.76)';g.beginPath();g.roundRect(101-width/2,1,width+8,sub?34:19,6);g.fill();
 g.fillStyle=color||'#E6EEF8';g.fillText(text,105,15,202);
 if(sub){g.font='500 10px JetBrains Mono,monospace';g.fillStyle='#B4C6DB';g.fillText(sub.slice(0,36),105,29,202);}
 const s=new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(c),transparent:true,depthWrite:false,depthTest:false}));
 s.material.map.colorSpace=THREE.SRGBColorSpace;
 s.userData.width=width+8;s.renderOrder=5;labels.add(s);return s;
}
function ago(h){return h<1?Math.round(h*60)+' min ago':(h<48?h.toFixed(1)+' h ago':(h/24).toFixed(1)+' d ago');}
// STATUS AT A GLANCE (Tetsu's first suggestion, 2026-09-21): green = measured fine, amber = not known, red = a condition is present
const OK=0x46E3A0, UNK=0xF2B84B, BAD=0xFF6B6B;
function statusColor(st){return st==='present'?BAD:(st==='absent'?OK:UNK);}
function word(c){return c===BAD?'red':(c===UNK?'amber':'green');}
// 2026-09-25 ("the pc app needs optimization"): the scene is rebuilt only when what the worlds SHOW changes (their
// names and colours); otherwise the clicked details are refreshed in place. A rebuild releases the old materials.
let lastSig='';const traders=[],botGeo=new THREE.SphereGeometry(0.035,8,8);let hovered=null;
function dispose(o){o.traverse(x=>{if(x.geometry&&x.geometry!==botGeo)x.geometry.dispose();if(x.material){if(x.material.map)x.material.map.dispose();x.material.dispose();}});}
// PC 3D, 2026-12-16. Frame the orbit plane at every camera azimuth, reserving space for
// the controls below it. Horizontal and vertical limits are independent on narrow screens.
let systemRadius=9.5,localEndpoint=null;
const knownNodes=new Map();
function fitCamera(radius,aspect,bottom){
 const slope=0.36,fov=26,b=Math.hypot(1,slope),tan=Math.tan(fov*Math.PI/360);
 const width=radius*Math.hypot(1/b,1/(0.91*aspect*tan));
 const height=radius*(1+(slope+0.05)/(bottom*tan))/b;
 return {R:Math.max(width,height)/b,slope,fov};
}
function layout(){if(!state)return;const d=state.detail||{};const hw=d.highway||{};
// the system's worlds: the nodes (his cells, each from its own /health), the phone, the forum, the money, the road
const items=[];const mesh=state.mesh||[];
// 2026-11-03, his words: "theres missing planets some should be moons of others", then "nodes should be planets".
// Every NODE is a planet -- A, B, C, D and the phone's node -- named with the machine it runs on. What belongs to a
// node is its moon: the phone's check-in circles the phone's node, and this node's own records (Highway, Money,
// Moltbook, read from this node) circle the node that is serving this page.
// Endpoint keys stay inside the page. Transient names and health never determine identity.
const selfId=(state.self&&state.self.node_id)||NODE,phoneId=d.phone&&d.phone.node_id;
let here=null,phoneNode=null;
mesh.forEach((m,i)=>{
 const key=JSON.stringify(['node',m.host||m.machine,m.port??i]);
 const id=m.node_id&&m.node_id!=='?'?m.node_id:null;
 if(id)knownNodes.set(key,id);
 const wid=knownNodes.get(key);
 if(m.me || (id&&id===selfId)){here=key;localEndpoint=key;}
 if(!id&&localEndpoint===key&&!here)here=key;
 if((phoneId&&id===phoneId)||m.phone===true||String(m.machine||'').trim().toLowerCase()==='phone')phoneNode=key;
 const nm='node '+(id||('slot '+(i+1)))+(m.me?' (here)':'')+(m.down?' (down)':'');
 items.push({key,name:nm,color:m.down?BAD:(m.degraded||!id?UNK:OK),sub:(m.machine?m.machine+' · ':'')+
  (m.down?'down':(m.degraded?'degraded · click for why':(!id?'identity unavailable':'up · height '+(m.chain_height??'?')))),
  detail:m,kind:'node',wid,wi:i});
});
// A cold page may have no matching endpoint. Keep the serving node and its records together,
// without treating a failed endpoint as a confirmed match or treating missing health as green.
if(!here){
 localEndpoint=null;here='local';
 items.push({key:here,name:selfId+' (this node)',color:statusColor(hw.node_down||'unknown'),
  sub:'node_down '+(hw.node_down||'unknown'),detail:state.self,kind:'node',wid:selfId,wi:0});
}
// A peer address alone cannot identify a handset. Preserve the peer information in the
// check-in detail until the mesh configuration or the phone identifies its own node.
const phoneDetail=phoneNode?d.phone:{...d.phone,identity:'unconfirmed',peers:state.peers||[]};
const ph=d.phone&&d.phone.last_checkin_hours;
// A375 Amendment 1: the phone's own witness of THIS PC. Normally the Phone orb is green when a check-in is recent --
// but the phone can see a degraded link the PC cannot: it has been MISSING the PC's answers even while a check-in
// gets through. When the phone's witness DISAGREES with the raw check-in freshness, the orb goes amber and says so.
const pw=d.phone&&d.phone.witness;
let pcol=ph!=null?(ph<1?OK:(ph<24?UNK:BAD)):UNK, psub=ph!=null?'checked in '+ago(ph):'no check-in on record';
if(pw&&pw.disagrees){pcol=UNK;psub='the phone reports a degraded link: its witness has been missing my answers'+(pw.fixed_missed!=null?' ('+pw.fixed_missed+' recent misses)':'');}
items.push({name:'Phone',color:pcol,sub:psub,detail:phoneDetail,kind:'phone',parent:phoneNode});
// Moltbook was green whenever a row existed, sent or not (measured 2026-09-28: 6 rows, 0 sent); green now means something went out
// A277 (2026-10-06): the same rule over a day, not over the last six attempts -- a round now tries ~200
const fd=d.forum_day||{},fs=fd.sent||0,ft=fd.tried||0;
items.push({name:'Moltbook',color:fs?OK:UNK,sub:ft?fs+' sent of '+ft+' tried, '+(fd.window_h||24)+' h':'nothing tried in '+(fd.window_h||24)+' h',detail:d.forum,kind:'forum',parent:here});
items.push({name:'Money',color:(d.money?(d.money.comfortable?OK:UNK):UNK),sub:d.money?(d.money.comfortable?'comfortable':'comfort not declared'):'not on record',detail:d.money,kind:'money',parent:here});
const hp=Object.keys(hw).filter(k=>hw[k]==='present'),hu=Object.keys(hw).filter(k=>hw[k]!=='absent'&&hw[k]!=='present');
// NO READING IS NOT "ALL CLEAR" (2026-11-13). When the highway read blows this page's deadline the state carries
// highway:null; that was drawn green, on the orb and on the mycelium. Unknown is amber here like everywhere else.
const hwNone=!Object.keys(hw).length;
const hcol=hp.length?BAD:((hu.length||hwNone)?UNK:OK);
CW.setMycelium(myc,hcol);
items.push({name:'Highway',color:hcol,sub:hp.length?hp.length+(hp.length===1?' alert':' alerts'):(hwNone?'no reading':(hu.length?hu.length+' unknown':'all clear')),detail:hw,kind:'highway',parent:here});
// HIS OTHER REPOSITORIES (2026-10-13, "implement the other repos into the apps also"): each a world on the outer ring,
// read from its clone on this PC. Green: committed and in step with GitHub; amber: work not committed, commits not
// pushed, no upstream to compare with, or only a last known reading. A genuine empty scan clears the ring.
const repos=state.repos||[];
const stale=state.repos_status==='last_known';
for(const r of repos){const amber=r.dirty||r.ahead||r.ahead==null;const age=r.last_commit_at?ago((Date.now()/1000-r.last_commit_at)/3600):'no commits';
 const sub=r.error?'unreadable':(r.dirty?r.dirty+' not committed':(r.ahead?r.ahead+' not pushed':(r.ahead==null?'no upstream':'in step · '+age)));
 items.push({name:r.name,color:stale||r.error||amber?UNK:OK,sub:stale?'last known':sub,detail:r,kind:'repo',wid:r.name,outer:true});}
for(const p of items)if(!p.key)p.key=p.kind+':'+p.name;
const sig=JSON.stringify(items.map(p=>[p.key,p.parent,p.name,p.color,p.sub,p.wid]));
if(sig===lastSig){items.forEach(p=>{const o=orbs.find(x=>x.userData.key===p.key);if(o)o.userData.detail=p.detail;});return;}
lastSig=sig;
// 2026-10-19: carry each orb's current orbit angle across a rebuild so a data refresh does not snap every planet
// back to its start position (that snap, every time a detector flapped, read as "not rotating smoothly").
const prevA=new Map(orbs.filter(o=>o!==tetsu).map(o=>[o.userData.key,o.userData.theta]));
for(const o of orbs.filter(o=>o!==tetsu)){scene.remove(o);dispose(o);}orbs.length=1;hovered=null;
for(const l of links.children){if(l.geometry!==botGeo)l.geometry.dispose();l.material.dispose();}links.clear();traders.length=0;
for(const s of labels.children){if(s.material.map)s.material.map.dispose();s.material.dispose();}labels.clear();
// THE MOTION (2026-11-03, his words: "the rotations arent the same or the orbits thats not logical how it is use physics
// and the universal design"). Every inner world used to share one radius and one speed, bobbing up and down twice an orbit.
// Now: one plane, one direction, Kepler. Each planet has its own track, with room for its moons, and its
// period grows as distance^(3/2) (T^2 ~ a^3), so inner worlds run and outer ones walk. Each orbit is a near-circular
// ellipse (e < 0.08) tilted a few degrees, swept faster near the star (equal areas in equal times). Moons circle their
// planet the same way, faster, and keep one face toward it (tidally locked). Planets spin on their own tilted axes at their
// own rates. The repos are a belt beyond the last planet. Derive orbit properties from stable keys, not status text.
const hash=(s,k)=>{let h=2166136261^k;for(let i=0;i<s.length;i++)h=Math.imul(h^s.charCodeAt(i),16777619);return ((h>>>0)%100000)/100000;};
const N0=0.0042,A0=2.4;
const planets=items.filter(p=>!p.parent&&!p.outer),belt=items.filter(p=>p.outer);
const satellites=key=>items.filter(p=>p.parent===key);
// Parents with many moons turn on the outside, without changing order when their health changes.
planets.sort((a,b)=>satellites(a.key).length-satellites(b.key).length);
const mk=(p,size)=>{const def=CW.worldFor(p.kind==='machine'?'repo':p.kind,p.wid,p.wi);const o=CW.planet(THREE,def,p.color,size);const u=o.userData;
 u.key=p.key;u.name=p.name;u.detail=p.detail;u.kind=p.kind;u.sub=p.sub;u.bad=p.color===BAD;u.word=word(p.color);
 u.e=0.005+0.015*hash(p.key,1);u.peri=hash(p.key,2)*Math.PI*2;u.inc=(hash(p.key,3)-0.5)*0.09;u.node=hash(p.key,4)*Math.PI*2;
 u.tilt=(hash(p.key,5)-0.5)*0.9;u.spin=0.0008+0.004*hash(p.key,6);o.rotation.z=u.tilt;
 u.label=label((def.repo||p.kind==='machine')?p.name:def.name+' · '+p.name,p.sub);scene.add(o);orbs.push(o);return o;};
const orbit=(o,a,n,start)=>{const u=o.userData;u.a=a;u.n=n;u.theta=prevA.get(u.key)??start;};
// Reserve each body's full excursion, from periapsis to apoapsis. Fixed-ratio spacing
// let the innermost surfaces intersect while sending the outer worlds behind the camera.
let edge=0;
for(const p of planets){
 const host=mk(p,0.42),parent=host.userData,kids=satellites(p.key);
 let reach=parent.radius;
 kids.forEach((child,j)=>{
  const o=mk(child,0.16),u=o.userData;u.host=host;u.spin=0;u.inc=(hash(child.key,9)-0.5)*0.3;
  const a=Math.max(0.76,(reach+u.radius+0.08)/(1-u.e));
  orbit(o,a,0.03*Math.pow(a/0.74,-1.5),(j/kids.length)*Math.PI*2);reach=a*(1+u.e)+u.radius;
 });
 const a=Math.max(A0,(edge+reach+0.09)/(1-parent.e));
 orbit(host,a,N0*Math.pow(a/A0,-1.5),hash(p.key,7)*Math.PI*2);edge=a*(1+parent.e)+reach;
}
const beltA=(edge+0.60)/0.98;
belt.forEach((p,i)=>{const a=beltA+0.6*hash(p.key,8),o=mk(p,0.24);
 orbit(o,a,N0*Math.pow(a/A0,-1.5),(i/belt.length)*Math.PI*2);edge=Math.max(edge,a*(1+o.userData.e)+0.24);
});
systemRadius=Math.max(4,edge+0.30);
// roads: the star to each planet, a planet to each of its moons; two bots on every road, one each way: what goes out comes back
for(const o of orbs){if(o===tetsu)continue;const from=o.userData.host||null;
 const g=new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(),new THREE.Vector3()]);const ln=new THREE.Line(g,new THREE.LineBasicMaterial({color:0x5CE1E6,transparent:true,opacity:from?0.3:0.16}));ln.userData.of=o;ln.userData.from=from;links.add(ln);
 for(const dir of [0,1]){const b=new THREE.Mesh(botGeo,new THREE.MeshBasicMaterial({color:dir?0xF4E9B0:0x9FF3F5}));b.userData={of:o,from,dir,ph:Math.random()};links.add(b);traders.push(b);}}
tetsu.userData.key='star';tetsu.userData.label=label('Tetsu','the star');}
// The roots, moon and toolbar use the same reading. Keep the underlying detector names available for diagnosis.
function highwayText(hw,note){
 const keys=Object.keys(hw||{}).sort(),active=keys.filter(k=>hw[k]==='present'),clear=keys.filter(k=>hw[k]==='absent');
 const unknown=keys.filter(k=>hw[k]!=='absent'&&hw[k]!=='present');
 const why={sweep_red:'The last full test run failed.',model_drift:'A model file differs from its approved copy or is missing.',
  schedule_stalled:'A scheduled job missed a run or is overdue.',threefold_witness:'Check the shared history and its supporting files.',
  mesh_source_split:'Peers report different versions of the running code.'};
 const sections=[!keys.length?'No reading yet.':active.length?'Red · checks need attention':unknown.length?'Amber · some checks are unknown':'All clear · green'];
 if(note)sections.push(note);
 if(active.length)sections.push('NEEDS ATTENTION ('+active.length+')\\n'+active.map(k=>k+(why[k]?'\\n  '+why[k]:'')).join('\\n'));
 if(unknown.length)sections.push('UNKNOWN ('+unknown.length+')\\n'+unknown.map(k=>k+(hw[k]==='unknown'?'':' · '+String(hw[k]))).join('\\n'));
 if(clear.length)sections.push('CLEAR ('+clear.length+')\\n'+clear.join('\\n'));
 return sections.join('\\n\\n');
}
// end Highway detail
const road=document.getElementById('road');
function roadInfo(){const d=state&&state.detail||{};return highwayText(d.highway,d.highway_note);}
road.onclick=()=>{
 selKey=orbs.find(o=>o.userData.kind==='highway')?.userData.key||null;
 const panel=document.getElementById('panel'),info=document.getElementById('info');
 document.getElementById('ptitle').textContent='Mycelium Highway';
 if(panel.classList.contains('min'))document.getElementById('pmin').click();
 info.textContent=roadInfo();info.scrollTop=0;
};
function drawReading(){
 layout();
 const orb=orbs.find(o=>o.userData.kind==='highway');
 if(!orb)return;
 road.dataset.level=orb.userData.word;
 road.textContent='Highway · '+orb.userData.sub;
 const title=document.getElementById('ptitle').textContent,info=document.getElementById('info');
 if(title==='Mycelium Highway')info.textContent=roadInfo();
 else if(title===(orb.userData.def?orb.userData.def.name+' · ':'')+orb.userData.name)
  info.textContent='MEASURED\\n'+roadInfo()+lifeText(orb.userData);
}
window.onState=drawReading;setTimeout(drawReading,2500);
function fmt(o){return o==null?'(not on record)':(typeof o==='object'?JSON.stringify(o,null,1).replace(/[{}"]/g,'').replace(/^\\s*\\n/gm,''):String(o));}
// CLICKING (his words, 2026-09-28: "the click feature needs refinement ... its not directly on the orbs"): the pick is
// on the SCREEN: the nearest world whose drawn disc (plus a 22 px margin) or whose name label is under the pointer.
const _v=new THREE.Vector3();
function pick(e){const k=cam.zoom*(innerHeight/2)/Math.tan(cam.fov*Math.PI/360);let best=null,bd=1e9;
 for(const o of orbs){_v.copy(o.position).project(cam);if(_v.z>1||_v.z< -1)continue;
  const sx=(_v.x+1)/2*innerWidth,sy=(1-_v.y)/2*innerHeight,depth=-_v.copy(o.position).applyMatrix4(cam.matrixWorldInverse).z;
  const r=(o.userData.radius||0.45)*o.scale.x*k/depth,d=Math.hypot(e.clientX-sx,e.clientY-sy);let score=d<r+22?d-r:1e9;
  const tag=o.userData.label;
  if(tag&&tag.visible){_v.copy(tag.position).project(cam);const lx=(_v.x+1)/2*innerWidth,ly=(1-_v.y)/2*innerHeight;
   if(Math.abs(e.clientX-lx)<tag.userData.width/2&&Math.abs(e.clientY-ly)<18)score=Math.min(score,-1);}
  if(score<bd){bd=score;best=o;}}
 return best?{object:best}:null;}
const sel=new THREE.Mesh(new THREE.RingGeometry(0.62,0.67,64),new THREE.MeshBasicMaterial({color:0x5CE1E6,transparent:true,opacity:0.9,side:THREE.DoubleSide,depthWrite:false}));sel.visible=false;scene.add(sel);let selKey=null;
const tip=document.getElementById('tip');
function hoverScale(o,on){o.scale.setScalar(on?1.12:1);}
canvas.addEventListener('pointermove',e=>{const h=pick(e),o=h?h.object:null;if(o!==hovered){if(hovered)hoverScale(hovered,false);hovered=o;if(o)hoverScale(o,true);canvas.style.cursor=o?'pointer':'default';}
 if(o){tip.style.display='block';tip.textContent=(o===tetsu?'Tetsu · the star':((o.userData.def?o.userData.def.name+' · ':'')+o.userData.name))+(o.userData.sub?'\\n'+o.userData.sub:'')+'\\nclick to meet its life';tip.style.left=Math.min(e.clientX+14,innerWidth-280)+'px';tip.style.top=(e.clientY+14)+'px';}else tip.style.display='none';});
canvas.addEventListener('pointerleave',()=>{tip.style.display='none';});
function lifeText(u){const def=u.def;if(!def)return '';const w=CW.describe(def,u.word);return '\\n\\nTHE WORLD OF '+w.name.toUpperCase()+'\\n'+w.strain+'\\n\\nITS LIFE\\n'+w.species.map(s=>'· '+s.name+': '+s.job).join('\\n')+'\\n\\nEvery world carries the codex: his story and the Ten Commandments (the Codex button, top left).';}
canvas.addEventListener('pointerdown',e=>{const hit=pick(e);const info=document.getElementById('info');if(!hit){return;}const u=hit.object.userData;const d=(state&&state.detail)||{};document.getElementById('ptitle').textContent=(u.def?u.def.name+' · ':'')+u.name;selKey=u.key;const pn=document.getElementById('panel');if(pn.classList.contains('min'))document.getElementById('pmin').click();
if(u.kind==='node'&&u.detail&&u.detail.me&&u.detail.degraded){fetch('/health').then(r=>r.json()).then(h=>{if(document.getElementById('ptitle').textContent.endsWith(u.name))info.textContent+='\\n\\nwhy, in its own words (/health):\\n- '+(h.warnings||[]).join('\\n- ');}).catch(()=>{});}
// A348d (2026-10-14): the immunity count is the words covenant_immunity.count_text gives (state.immunity.count); joined here
// it read "on, 27 of 0 today" under his no-ceiling grant. A node not yet restarted sends no count: the bare day count shows.
if(u.name==='Tetsu'){info.textContent='Tetsu, the star at the centre -- the one you talk with.\\n'+CW.STAR.role+'\\n\\nvoice pitch '+voice.pitch+' rate '+voice.rate+(state&&state.immunity?'\\nimmunity: '+(state.immunity.granted?(state.immunity.paused?'paused':'on, '+(state.immunity.count||(state.immunity.passes_today+' today'))):'none'):'')+(d.queue!=null?'\\nteacher\\'s queue: '+d.queue+' row(s)':'')+(state&&state.register?'\\n\\nhow he talks: '+state.register:'')+(d.brief?'\\n\\n'+d.brief:'');return;}
let m='';
if(u.kind==='node'){const x=u.detail||{};m=u.name+(x.port?' · port '+x.port:'')+'\\nversion '+(x.version||'?')+'\\nheight '+(x.chain_height??'?')+'\\npeers '+(Array.isArray(x.peers)?x.peers.length:(x.peers??'?'))+'\\nsource '+(x.source||(x.source_sha256?x.source_sha256.slice(0,12):'?'))+(x.degraded?'\\ndegraded: yes':'')+(x.down?'\\nDOWN '+(x.why||''):'');}
else if(u.kind==='phone'&&u.detail&&u.detail.peer){m=u.name+'\\n'+u.detail.peer+'\\n'+u.detail.note;}
else if(u.kind==='highway'){m=roadInfo();info.scrollTop=0;}
else if(u.kind==='forum'){const rows=u.detail||[];m='Moltbook, the last replies that went out (free and Tetsu):\\n'+(rows.length?rows.map(r=>(r.t||'').slice(0,16)+' '+(r.actor||'free')+' '+r.kind+' '+(r.sent?'SENT':'not sent')+' -> '+(r.to||'')+'\\n   '+(r.text||'')).join('\\n'):'(nothing sent yet)');}
else if(u.kind==='repo'){const x=u.detail||{};
 const note=state.repos_status==='last_known'?'\\nLast known scan · '+new Date(state.repos_as_of*1000).toLocaleString():'';
 m='the repository '+x.name+note+(x.error?'\\nunreadable: '+x.error:'\\nlast commit '+(x.last_commit_at?ago((Date.now()/1000-x.last_commit_at)/3600):'none')+'\\nbranch '+(x.branch||'?')+'\\nnot committed: '+(x.dirty??'?')+'\\nnot pushed: '+(x.ahead==null?'no upstream to compare':x.ahead)+'\\nread from its clone on this PC');}
else{m=u.name+'\\n'+fmt(u.detail);}
info.textContent='MEASURED\\n'+m+lifeText(u);});
// CENTRED ON THE SUN (2026-10-13, his words: "center universe mid screen around their sun so its center screen for
// me"): the canvas is sized to the window every frame it changes (a resize the browser never announced left the
// drawing stretched off-centre), and the camera looks straight at Tetsu, so the star is the middle of the screen.
let vw=0,vh=0;function resize(){vw=innerWidth;vh=innerHeight;renderer.setSize(vw,vh);cam.aspect=vw/vh;cam.updateProjectionMatrix();}addEventListener('resize',resize);resize();
const zoomBy=factor=>{cam.zoom=factor?Math.max(0.65,Math.min(4,cam.zoom*factor)):1;cam.updateProjectionMatrix();};
document.getElementById('zoomin').onclick=()=>zoomBy(1.2);
document.getElementById('zoomout').onclick=()=>zoomBy(1/1.2);
document.getElementById('fitview').onclick=()=>zoomBy(0);
canvas.addEventListener('wheel',e=>{if(e.ctrlKey||e.metaKey)return;e.preventDefault();zoomBy(e.deltaY<0?1.10:1/1.10);},{passive:false});
const talk=document.getElementById('talk');
function frameSystem(t){
 const bottom=Math.max(0.40,1-2*(talk.offsetHeight+30)/vh);
 const {R,slope,fov}=fitCamera(systemRadius,cam.aspect,bottom);
 const far=Math.max(200,2*R+systemRadius);
 if(cam.fov!==fov||cam.far!==far){cam.fov=fov;cam.far=far;cam.updateProjectionMatrix();}
 cam.position.set(Math.sin(t*0.05)*R,R*slope,Math.cos(t*0.05)*R);cam.lookAt(0,0,0);cam.updateMatrixWorld();
 // Only the mat and its pulses scale. The roots already use live world coordinates.
 const scale=systemRadius/9.5;
 for(const layer of [myc.userData.net,myc.userData.spores])layer.scale.set(scale,1,scale);
}
const tags=document.getElementById('tags');
let allTags=false;
tags.onclick=()=>{allTags=!allTags;tags.setAttribute('aria-pressed',String(allTags));};
// Try below if there is no space above. Keep the controls, labels and discs clear.
function tagSlot(x,y,half,gap,width,bottom,used,force){
 const tx=Math.max(half+4,Math.min(width-half-4,x));
 for(const dy of [-gap,gap,-gap-39,gap+39,-gap-78,gap+78]){
  const cy=y+dy;if(cy<19||cy>bottom-19)continue;
  if(used.every(b=>Math.abs(b.x-tx)>b.half+half+3||Math.abs(b.y-cy)>b.h+18))
   return {x:tx,y:cy,half,h:18};
 }
 return force?{x:tx,y:Math.min(bottom-19,Math.max(19,y-gap)),half,h:18}:null;
}
// end tagSlot
const overlays=['panel','hud','legend','view','chatwin'].map(id=>document.getElementById(id));
function placeLabels(){
 const k=cam.zoom*vh/(2*Math.tan(cam.fov*Math.PI/360)),used=[],targets=[];
 for(const el of overlays){
  const b=el.getBoundingClientRect();
  if(b.width&&b.height)used.push({x:b.left+b.width/2,y:b.top+b.height/2,half:b.width/2,h:b.height/2});
 }
 for(const o of orbs){
  const u=o.userData,s=u.label;if(!s)continue;
  const depth=-_v.copy(o.position).applyMatrix4(cam.matrixWorldInverse).z;
  const v=_v.copy(o.position).project(cam),x=(1+v.x)*vw/2,y=(1-v.y)*vh/2;
  s.visible=false;
  if(depth<=0||x<0||x>vw||y<0||y>vh)continue;
  const r=u.radius*o.scale.x*k/depth;
  used.push({x,y,half:r,h:r});
  const focus=o===hovered||u.key===selKey;
  if(u.kind==='repo'&&!focus&&!allTags&&cam.zoom<=1.25)continue;
  targets.push({s,x,y,z:v.z,depth,gap:r+22,focus,priority:focus?0:(u.kind==='repo'?3:(u.host?2:1))});
 }
 targets.sort((a,b)=>a.priority-b.priority);
 for(const {s,x,y,z,depth,gap,focus} of targets){
  const pos=tagSlot(x,y,s.userData.width/2,gap,vw,vh-talk.offsetHeight-24,used,allTags||focus);
  if(!pos)continue;
  used.push(pos);s.visible=true;
  s.position.set(pos.x*2/vw-1,1-pos.y*2/vh,z).unproject(cam);
  s.scale.set(210*depth/k,36*depth/k,1);
 }
}
let t=0,last=performance.now();const sunPos=new THREE.Vector3(),ORIGIN=new THREE.Vector3();
// 2026-10-19 ("the planets don't rotate smoothly"): advance by ELAPSED time, not a fixed step per frame, so motion
// is identical at 60fps and smooth (not juddery) when the frame rate dips or the tab is throttled. df=1 at 60fps;
// capped at 4 so a long stall (a 15s data refresh, a GC) resumes without a jump.
function frame(){const now=performance.now();let df=(now-last)/16.667;last=now;if(df>4)df=4;t+=0.01*df;CW.tickStar(tetsu,t);
 // Kepler: the true anomaly advances at n(1+e cos v)^2/(1-e^2)^(3/2) -- faster near the star; planets are placed before
 // their moons in orbs, so a moon reads its planet's position for this frame
 for(const o of orbs){if(o===tetsu)continue;const u=o.userData;if(u.a==null)continue;const w=1+u.e*Math.cos(u.theta-u.peri);u.theta+=u.n*df*w*w/Math.pow(1-u.e*u.e,1.5);
  const r=u.a*(1-u.e*u.e)/(1+u.e*Math.cos(u.theta-u.peri)),c=u.host?u.host.position:ORIGIN;
  o.position.set(c.x+Math.cos(u.theta)*r,c.y+Math.sin(u.theta-u.node)*r*Math.sin(u.inc),c.z+Math.sin(u.theta)*r);
  CW.tick(o,t,sunPos,u.spin*df);if(u.host)u.surface.rotation.y=-u.theta;   // a moon keeps one face to its planet
  if(u.bad)u.atmoU.uGlow.value=0.7+0.5*(0.5+0.5*Math.sin(t*5));}
 if(innerWidth!==vw||innerHeight!==vh)resize();
 frameSystem(t);CW.tickMycelium(myc,t,orbs.slice(1));placeLabels();
 for(const l of links.children){if(l.isLine){const p=l.geometry.attributes.position,f=l.userData.from?l.userData.from.position:ORIGIN,a=l.userData.of.position;p.setXYZ(0,f.x,f.y,f.z);p.setXYZ(1,a.x,a.y,a.z);p.needsUpdate=true;}}
 for(const b of traders){const k=(t*0.35+b.userData.ph)%1,f=b.userData.from?b.userData.from.position:ORIGIN;b.position.copy(f).lerp(b.userData.of.position,b.userData.dir?k:1-k);}
 const so=selKey&&orbs.find(o=>o.userData.key===selKey);sel.visible=!!so;if(so){sel.position.copy(so.position);sel.quaternion.copy(cam.quaternion);sel.scale.setScalar((so.userData.radius||0.45)/0.45*1.4);}
 renderer.render(scene,cam);requestAnimationFrame(frame);}frame();
}
</script>
</body></html>
"""


def worlds_js():
    """docs/worlds/covenant_worlds.js, the planet engine both apps load (A340), inlined into the page."""
    try:
        with open(os.path.join(HERE, "docs", "worlds", "covenant_worlds.js"), encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return "window.CovenantWorlds=null;"


PAGE = PAGE.replace("__WORLDS_JS__", worlds_js())


_page_cache = {"mtime": None, "page": None}


def current_page():
    """PAGE as this file says it NOW, not as it said when the node started (2026-09-28: the app's Mic,
    Stop and Copy landed on disk and the running node kept serving the page it had imported). Re-read
    only when the file's mtime moves; a file that fails to load mid-edit serves the last good page."""
    try:
        mt = os.stat(__file__).st_mtime
        if _page_cache["mtime"] != mt:
            import importlib.util
            spec = importlib.util.spec_from_file_location("_covenant_pc3d_page", __file__)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _page_cache.update(mtime=mt, page=mod.PAGE)
    except Exception:                                            # noqa: BLE001
        pass
    return _page_cache["page"] or PAGE


def page_sha(page=None):
    import hashlib
    return hashlib.sha256((page or current_page()).encode("utf-8")).hexdigest()[:12]


HIGHWAY_CORE = ("node_down", "sweep_red", "source_drift", "watchdog_stale", "manifest_stale", "stale_test_mesh",
                "phone_build_behind_core")


def _bounded(fn, default, seconds=3.0, label=None):
    """Defense-in-depth for /pc/3d/state: run one detail source with a hard deadline; return `default` if it
    exceeds it, AND record which source blew the deadline (ops/pc3d_slow.jsonl) so it is NAMED, never masked.
    The index.lock root cause is already fixed (git reads use --no-optional-locks / GIT_OPTIONAL_LOCKS=0);
    this sits on top so no single source -- a node /health, the phone, the forum, git repo discovery on a
    loaded box -- may ever hold the status page. Reads only, so the abandoned daemon thread is safe."""
    import threading
    box = {"v": default, "done": False}
    def _run():
        try:
            box["v"] = fn()
        except Exception:                                        # noqa: BLE001
            pass
        finally:
            box["done"] = True
    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(seconds)
    if not box["done"]:
        try:
            import json as _j, os as _o, time as _tm
            with open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "ops", "pc3d_slow.jsonl"), "a", encoding="utf-8") as _fh:
                _fh.write(_j.dumps({"t": _tm.time(), "source": label or getattr(fn, "__name__", "?"), "deadline_s": seconds}) + "\n")
        except Exception:                                        # noqa: BLE001
            pass
    return box["v"]


def highway_detail(H):
    """({detector: 'present'|'absent'|'unknown'} for EVERY registered detector, note or None).

    A288 (2026-10-06, his words: "keep expanding the highway"). The orb read seven fixed detectors; the road had
    grown to 25, and eighteen of them -- public_ci_red, mesh_source_split, every one added that day (Tetsu's two,
    sweep currency, a stalled ambassador, the scheduler, Moltbook strikes, failing asks) -- never reached the orb:
    "Highway green" was a reading of 7 of 25. Now: every detector, from the watchdog's own last pass when it is
    fresh (sensing all of them here is most of a cold read, profiled 2026-09-25). When that pass is stale or
    predates a detector, the seven core ones are sensed here and the rest are UNKNOWN -- amber, which is also how
    a watchdog that stopped sensing shows. LOWER-CASE whatever arrives (PC1z6: the page colours by 'present')."""
    names = list(H.DETECTORS)
    seen = H.last_sense()
    if seen is not None and all(k in seen for k in names):
        return {k: str(seen[k] or "unknown").lower() for k in names}, None
    # 2026-11-13: read with this machine's profile (covenant_highway.machine_profile). On a PC that is not the one
    # the road was written for, the core read asked 127.0.0.1 for nodes it does not host, took 6 s against this
    # page's 3 s deadline, and the orb was left with NO reading -- which the page then drew green.
    profile = getattr(H, "machine_profile", None)
    here = profile() if profile else None
    sensed = H.sense(only=list(HIGHWAY_CORE), machine=here) if here is not None else H.sense(only=list(HIGHWAY_CORE))
    out = {k: str((v or {}).get("state") or "unknown").lower() for k, v in sensed.items()}
    not_here = (here or {}).get("not_applicable") or {}
    rest = [k for k in names if k not in out]
    for k in rest:
        # A detector that does not describe this machine is not "unknown" here: there is nothing to know.
        out[k] = "absent" if k in not_here else "unknown"
    rest = [k for k in rest if k not in not_here]
    return out, ("the watchdog's full pass is not fresh here (stale, or older than %d detector(s)); the %d core "
                 "detectors were read now and the rest are unknown" % (len(rest), len(sensed)))


def _last_checkin_witness(path=None, now=None, max_age_h=6.0):
    """The phone's own witness reading from its newest check-in (A375 Amendment 1), or None. {charge, theta, beats,
    fixed_missed, spiking_silent, fixed_silent, agree, disagrees, age_h}. None when no reading, or it is stale
    (older than max_age_h: a disagreement from a day ago is not news), so the page shows nothing invented."""
    import io
    import json as _json
    import time as _time
    p = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "ops", "phone_checkins.jsonl")
    try:
        with io.open(p, encoding="utf-8") as fh:
            rows = fh.readlines()
    except OSError:
        return None
    for line in reversed(rows[-50:]):                 # the newest check-in that carries a witness reading
        line = line.strip()
        if not line:
            continue
        try:
            r = _json.loads(line)
        except ValueError:
            continue
        w = r.get("pc_witness")
        if isinstance(w, dict) and w:
            age_h = ((now if now is not None else _time.time()) - float(r.get("at") or 0)) / 3600.0
            if age_h > max_age_h:
                return None
            out = {k: w[k] for k in ("charge", "theta", "beats", "fixed_missed", "spiking_silent", "fixed_silent", "agree") if k in w}
            out["disagrees"] = w.get("agree") is False
            out["age_h"] = round(age_h, 1)
            return out
    return None


REPO_OWNER = "lawless1987"
REPO_TTL = 300.0
_repo_cache = {"base": None, "t": 0.0, "rows": None}
_repo_scan = threading.Lock()
_scanning_roots = set()


def _repo_base():
    return os.environ.get("COVENANT_REPOS_HOME") or os.path.dirname(HERE)


def _repo_state():
    """Keep the last completed scan for this root during a slow refresh. Never wait on another scan."""
    base = _repo_base()

    def scan():
        # A worker for an earlier root can still be visiting its directories after the
        # caller switched roots. Serialize registration only, never discovery across roots.
        lock = _repo_scan
        if not lock.acquire(blocking=False):
            return None
        try:
            if base in _scanning_roots:
                return None
            _scanning_roots.add(base)
        finally:
            lock.release()
        try:
            return repos_detail(strict=True, scan_base=base)
        finally:
            with lock:
                _scanning_roots.discard(base)

    # The bounded worker can finish late and refresh the in-memory cache for the next poll.
    rows = _bounded(scan, None, label="repos")
    if rows is not None:
        return {"repos": rows, "repos_status": "current"}
    saved = _repo_cache.copy()
    if saved["base"] == base and saved["rows"] is not None:
        return {"repos": saved["rows"], "repos_status": "last_known", "repos_as_of": saved["t"]}
    return {"repos": [], "repos_status": "unknown"}


def repos_detail(home=None, now=None, run=None, *, strict=False, scan_base=None):
    """His other repositories as the worlds on the outer ring (A340, 2026-10-13, his words: "implement the other
    repos into the apps also"). Found by DISCOVERY, never by a list: every folder beside this checkout holding a
    `.git`, whose origin is his on GitHub, or another clone on this PC (a local-only repository). Someone else's
    code is left out; a second clone of the same repository counts once (the one with the newest commit); this
    checkout is the system itself, the star's realm, and is not a world of its own.

    Each row: name, last_commit_at (unix seconds), branch, dirty (paths git reports changed, untracked included),
    ahead (commits not on the upstream; None when there is no upstream to compare with), or error. Read from the
    clone only -- no network, so "ahead" is against what this clone last fetched. The names stay on this PC: they
    leave it only in this route's answer, which is tailnet and loopback only. With strict=True an unreadable
    root aborts the scan, and so do identity queries that fail in every folder asked. One folder whose query fails
    is a row with an error, and the others are read (A603: one dead worktree link hid every repository). A missing
    remote (exit 2) still follows the usual owner and local-clone filters."""
    import re
    import time as _t
    now = _t.time() if now is None else now
    base = home or scan_base or _repo_base()
    cached = _repo_cache.copy()
    if (home is None and cached["base"] == base and cached["rows"] is not None
            and 0 <= now - cached["t"] < REPO_TTL):
        return cached["rows"]
    if run is None:
        import covenant_quiet
        run = covenant_quiet.run
    # COVENANT_REPOS_HOME: where his repositories live on a PC laid out differently from the laptop. On TETSU they are
    # the bare mirrors in mirror\src\own (2026-11-03: his words "there used to be more where are they?" -- node D found
    # no folder beside its checkout and drew no outer ring at all).
    try:
        names = sorted(os.listdir(base))
    except OSError:
        if strict:
            raise
        return []
    best, answered, unread = {}, 0, []
    for d in names:
        p = os.path.join(base, d)
        # a bare mirror (<name>.git with HEAD and objects, no working tree) counts as that repository
        bare = d.endswith(".git") and os.path.isfile(os.path.join(p, "HEAD")) and os.path.isdir(os.path.join(p, "objects"))
        # .git is a FILE in a linked worktree (Sentinel-Witness-trading is one); exists, not isdir
        if (not bare and not os.path.exists(os.path.join(p, ".git"))) or os.path.normcase(os.path.abspath(p)) == os.path.normcase(HERE):
            continue

        def g(*a, p=p):
            # Root cause of sweep_red (2026-10-24, pinned by faulthandler): repo discovery's read-only git
            # calls contended for the index.lock with the watchdog's own `git fetch` during the sweep, so a
            # read blocked ~20 s and /pc/3d/state hung past its cap. GIT_OPTIONAL_LOCKS=0 makes these reads
            # NEVER take the index.lock (git's canonical answer for `git status` vs a concurrent git op), so
            # they cannot contend -- the actual cause, not the symptom. The 8 s timeout is only a safety net;
            # a read that still cannot complete fails fast and that repo reads amber (PC1z9), never holding
            # the page.
            try:
                _env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")
                r = run(["git", "-C", p] + list(a), capture_output=True, text=True, timeout=8, env=_env)
            except Exception:                                    # noqa: BLE001
                if strict and a[:2] == ("remote", "get-url"):
                    raise
                return None
            # A failed command (for example, an ownership refusal) tells us nothing about the origin.
            if strict and a[:2] == ("remote", "get-url") and r.returncode not in (0, 2):
                raise OSError("repository identity unavailable")
            return r.stdout.strip() if r.returncode == 0 else None
        try:
            url = g("remote", "get-url", "origin") or (g("remote", "get-url", "github") if bare else "") or ""
            answered += 1
        except Exception as e:                                   # noqa: BLE001 -- raised with strict only
            unread.append((d, e))
            continue
        m = re.search(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?$", url)
        if m:
            if m.group(1).lower() != REPO_OWNER:
                continue
            name = m.group(2)
        elif bare:
            name = d[:-4]
        elif url and os.path.isdir(url):
            name = d
        else:
            continue
        if name.lower() == os.path.basename(HERE).lower():
            continue
        row = {"name": name}
        ct = g("log", "-1", "--format=%ct")
        if ct is None:
            row["error"] = "git could not read its history"
        else:
            row["last_commit_at"] = int(ct) if ct.isdigit() else None
            row["branch"] = g("rev-parse", "--abbrev-ref", "HEAD")
            if bare:
                # no working tree, so nothing uncommitted; "ahead" is against the mirror's copy of GitHub's main
                row["dirty"] = 0
                ah = g("rev-list", "--count", "refs/remotes/github/main..HEAD")
            else:
                st = g("status", "--porcelain")
                row["dirty"] = len([x for x in (st or "").splitlines() if x.strip()]) if st is not None else None
                ah = g("rev-list", "--count", "@{u}..HEAD")
            row["ahead"] = int(ah) if ah and ah.isdigit() else None
        # a repository's own clone outranks a linked worktree of it (a PR branch has no upstream to read);
        # between two of the same kind, the newer commit wins
        row["_rank"] = (os.path.isdir(os.path.join(p, ".git")), row.get("last_commit_at") or 0)
        prev = best.get(name.lower())
        if prev is None or row["_rank"] > prev["_rank"]:
            best[name.lower()] = row
    if unread and not answered:
        raise unread[0][1]                                       # git answered nowhere: no reading, not a ring of errors
    for d, _e in unread:                                         # which repository it is cannot be known, so its folder names it
        best.setdefault(d.lower(), {"name": d, "error": "git could not say which repository this is"})
    rows = sorted(({k: v for k, v in r.items() if k != "_rank"} for r in best.values()), key=lambda r: r["name"].lower())
    # A late worker must never replace the snapshot after switching discovery roots.
    if home is None and base == _repo_base():
        _repo_cache.update(base=base, t=now, rows=rows)
    return rows


def heal_detail(path=None, keep=5):
    """The highway's last repairs that RAN (not dry runs), oldest first, from its own ledger (ops/highway.jsonl):
    what the page shows in place of A215's button (A340, his words: "if the self heal works right i shouldn't need
    the button"). Each row: t, remedy, detector, ok (False when the ledger says the remedy did not fix it)."""
    path = path or os.environ.get("COVENANT_HIGHWAY_LEDGER") or os.path.join(HERE, "ops", "highway.jsonl")
    out = []
    try:
        with open(path, "rb") as fh:
            fh.seek(0, 2)
            fh.seek(max(0, fh.tell() - 256 * 1024))
            tail = fh.read().decode("utf-8", "replace")
    except OSError:
        return []
    for ln in tail.splitlines():
        try:
            r = json.loads(ln)
        except ValueError:
            continue
        # A348d (2026-10-14): the highway grades a repair in "outcome" (covenant_highway.apply_remedy, grade_started);
        # no row carries a "fixed" key (0 of 2376, the 10-14 audit), so ok was None for every row and a repair that did not fix
        # read as a plain one. A late grade has no "ran" (it answers a start that ran), so it is read too, at its own time.
        if r.get("remedy") and not r.get("dry_run") and (r.get("ran") or r.get("graded_late")):
            out.append({"t": str(r.get("t") or "")[:19], "remedy": r.get("remedy"), "detector": r.get("detector"),
                        "ok": {"fixed": True, "did not fix": False}.get(r.get("outcome"))})
    return out[-keep:]


FORUM_KINDS = ("reply", "own_post", "tetsu_reply", "tetsu_post", "intro")
FORUM_WINDOW_S = 86400


def forum_detail(rows, now=None):
    """(the last 6 SENT forum rows, {sent, tried, window_h}) over the last FORUM_WINDOW_S.

    A277 (2026-10-06). The Moltbook orb read the last 6 ATTEMPTS and was green when one of them went out
    (the 09-28 rule: "green now means something went out"). A270 made a round try ~200 people, so the last 6
    were nearly always held: on the day free's first reply in weeks went out (13:46Z), the orb read
    "0 of 6 sent" amber. The rule stands; the window it is measured over is now a day, not six rows. Live
    sends only -- a dry run reaches no one."""
    import calendar
    import time as _t
    now = _t.time() if now is None else now
    sent_rows, sent, tried = [], 0, 0
    for r in rows or []:
        if r.get("kind") not in FORUM_KINDS or r.get("dry_run"):
            continue
        at = r.get("at")
        if at is None:
            try:
                at = calendar.timegm(_t.strptime(str(r.get("t", "")), "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                at = None
        if r.get("sent"):
            sent_rows.append(r)
        if at is not None and now - float(at) <= FORUM_WINDOW_S:
            tried += 1
            sent += bool(r.get("sent"))
    shown = [{"t": r.get("t"), "kind": r.get("kind"), "actor": r.get("actor", "free"), "sent": True,
              "to": r.get("author") or r.get("target") or r.get("title"), "text": str(r.get("text") or "")[:160]}
             for r in sent_rows[-6:]]
    return shown, {"sent": sent, "tried": tried, "window_h": FORUM_WINDOW_S // 3600}


def register(api, caller, refused, cov):
    """Two routes beside the sister interface: the page and its state. Tailnet and loopback only."""
    from flask import jsonify

    @api.app.route("/pc/3d", methods=["GET"])
    def pc_3d():
        ok, addr = caller()
        if not ok:
            return ("this door answers the tailnet only -- you are %s" % (addr or "unknown"), 403,
                    {"Content-Type": "text/plain; charset=utf-8"})
        page = current_page()
        html = (page.replace("__SYMBOL__", symbol_svg())
                    .replace("__PAGESHA__", page_sha(page))
                    .replace("__NODE__", str(getattr(api.node, "node_id", "") or "node"))
                    .replace("__VERSION__", str(getattr(cov, "COVENANT_VERSION", "")))
                    .replace("__SOURCE__", str(getattr(cov, "CORE_SOURCE_SHA12", "") or "unreadable")))
        return html, 200, {"Content-Type": "text/html; charset=utf-8"}

    @api.app.route("/pc/3d/history", methods=["GET"])
    def pc_3d_history():
        """This caller's last 40 exchanges with Tetsu (agent and council), oldest first, so the
        page opens on the conversation (2026-09-26, "so its not gone before i respond").
        Withheld answers are shown as withheld, with the reason, never dropped."""
        ok, addr = caller()
        if not ok:
            return refused(addr)
        path = os.environ.get("COVENANT_ASK_LOG") or os.path.join(HERE, "ops", "chat", "ask_log.jsonl")
        turns = []
        try:
            with open(path, "rb") as fh:
                fh.seek(0, 2)
                fh.seek(max(0, fh.tell() - 1024 * 1024))
                tail = fh.read().decode("utf-8", "replace")
            for ln in tail.splitlines():
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("kind") in ("agent", "council") and r.get("from") == addr:
                    # A456: what stood beside the answer comes back with it after a reload (held, immune, and how
                    # much earlier talk was in his view), so a held turn does not turn into an ordinary one.
                    f0 = next((f for f in (r.get("fit") or []) if isinstance(f, dict)), {})
                    turns.append({"t": r.get("t"), "q": str(r.get("text", ""))[:4000], "a": str(r.get("answer", ""))[:4000],
                                  "withheld": bool(r.get("withheld")), "why": str(r.get("message", ""))[:300] if r.get("withheld") else "",
                                  "held": bool(r.get("alleges_nothing")) and not r.get("withheld"), "immune": bool(r.get("immune")),
                                  "fit": [{"dropped": f0.get("dropped") if isinstance(f0.get("dropped"), int) else 0,
                                           "kept": f0.get("kept") if isinstance(f0.get("kept"), int) else 0}]})
        except OSError:
            turns = []
        return jsonify({"turns": turns[-40:]})

    _cache = {"t": 0.0, "body": None}

    @api.app.route("/pc/3d/state", methods=["GET"])
    def pc_3d_state():
        ok, addr = caller()
        if not ok:
            return refused(addr)
        import time as _time
        # Measured 2026-09-21: a cold state read took 8.4 s (the highway's sense reads the
        # process list through PowerShell). Cached STATE_TTL seconds; the page polls slower.
        if _cache["body"] is not None and _time.time() - _cache["t"] < STATE_TTL:
            return jsonify(_cache["body"])
        node = api.node
        self_h = {"node_id": getattr(node, "node_id", None), "version": getattr(cov, "COVENANT_VERSION", None),
                  "chain_height": len(getattr(node, "chain", []) or []), "source_sha256": getattr(cov, "CORE_SOURCE_SHA256", None)}
        peers = []
        try:
            for p in (getattr(node, "peers", None) or []):
                peers.append({"node_id": str(p)[:60]})
        except Exception:                                        # noqa: BLE001
            peers = []
        self_h["peers"] = peers
        out = {"self": self_h, "peers": peers, "peer_health": {}, "voice": None, "register": None, "immunity": None, "mesh": [],
               "page": page_sha()}
        # THE MESH AS DISTINCT ORBS (his words the same evening: "why 3 identical tetsus? the nodes
        # should be different orbs in the one"): every node of the local mesh read from its own
        # /health with its own height, peers and source. A peer address alone cannot identify
        # the phone. One Tetsu; the nodes are his cells.
        try:
            import urllib.request as _ur
            import json as _json
            for machine, host, port in mesh_targets():
                try:
                    with _ur.urlopen("http://%s:%d/health" % (host, port), timeout=3) as r:
                        h = _json.loads(r.read().decode("utf-8", "replace"))
                    # /health reports `peers` as a COUNT (an int, since the first commit);
                    # len() of it threw, and the bare except below filed every live node
                    # as down (measured 2026-09-25: all three "down" while each answered
                    # in 0.02 s). A list is still counted, if one ever arrives.
                    _p = h.get("peers")
                    _np = len(_p) if isinstance(_p, (list, tuple)) else int(_p or 0)
                    out["mesh"].append({"node_id": h.get("node_id") or "?", "port": port, "version": h.get("version"),
                                        "chain_height": h.get("chain_height"), "peers": _np,
                                        "source": (h.get("source_sha256") or "")[:12], "degraded": bool(h.get("degraded")),
                                        "me": h.get("node_id") == self_h["node_id"], "machine": machine, "host": host})
                except Exception as _e:                          # noqa: BLE001
                    # A 429 is the node ANSWERING that it is rate-limiting this caller: up, not down (measured
                    # 2026-11-03: A, B, C drawn "(down)" from TETSU while each answered /health in 0.03 s).
                    if getattr(_e, "code", None) == 429:
                        out["mesh"].append({"node_id": "?", "port": port, "degraded": True, "machine": machine, "host": host,
                                            "why": "answered 429: up, rate-limiting this reader"})
                        continue
                    # the reason rides with the orb, so "down" is never a guess again
                    out["mesh"].append({"node_id": "?", "port": port, "down": True, "machine": machine, "host": host,
                                        "why": "%s: %s" % (type(_e).__name__, str(_e)[:120])})
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_persona
            p = covenant_persona.load()
            out["voice"] = covenant_persona.clamp_voice(p.get("voice"))
            out["register"] = str(p.get("register") or "")[:400]
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_immunity
            st = covenant_immunity.status()
            # A348d: "count" is the day's count in words (covenant_immunity.count_text), which the page shows as is.
            out["immunity"] = {k: st.get(k) for k in ("granted", "paused", "passes_today", "per_day", "count")}
        except Exception:                                        # noqa: BLE001
            pass
        # MORE DETAIL (his words the same hour: "more detail in the app") and Tetsu's own
        # suggestions (asked through the council, 2026-09-21): node status at a glance,
        # Moltbook on the orbs. Every field below is a record the tree already keeps; a
        # record that cannot be read is null, never invented.
        out["detail"] = {"brief": None, "highway": None, "phone": None, "money": None, "forum": None, "queue": None}
        # Each source below is bounded by _bounded(): no single one may hold the page (defense-in-depth
        # over the committed index.lock root-cause fix; a source that blows its deadline is named in
        # ops/pc3d_slow.jsonl, never silently masked).
        try:
            import covenant_persona
            out["detail"]["brief"] = _bounded(covenant_persona.brief, None, label="brief")
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_highway
            out["detail"]["highway"], note = _bounded(lambda: highway_detail(covenant_highway), (None, None), label="highway")
            if note:
                out["detail"]["highway_note"] = note
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_reconnect
            s = _bounded(covenant_reconnect.signs_of_him, {}, label="phone") or {}
            out["detail"]["phone"] = {"last_checkin_hours": (s.get("phone") or {}).get("hours"), "last_chat_hours": (s.get("chat") or {}).get("hours")}
            # A375 Amendment 1: the phone's own witness of THIS PC, carried up in its last check-in. A disagreement
            # (the phone reports it has been missing the PC's answers while check-ins still arrive) is the finding
            # the PC cannot see on its own. A reading older than six hours is stale and not shown.
            w = _bounded(_last_checkin_witness, None, label="witness")
            if w is not None:
                out["detail"]["phone"]["witness"] = w
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_tetsu_money
            ms = _bounded(covenant_tetsu_money.status, {}, label="money.status") or {}
            h = _bounded(covenant_tetsu_money.holdings, {}, label="money.holdings") or {}
            out["detail"]["money"] = {"comfortable": ms.get("comfortable"), "paper_hypotheses": ms.get("paper_hypotheses"),
                                      "profitable": len(ms.get("profitable") or []), "needed": ms.get("needed"),
                                      "rule5": (ms.get("rule5") or {}).get("why"), "above_floor_usd": h.get("above_floor_usd"),
                                      "balance_age_h": h.get("age_h")}
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_free_will
            out["detail"]["forum"], out["detail"]["forum_day"] = _bounded(lambda: forum_detail(covenant_free_will.sends()), (None, None), label="forum")
        except Exception:                                        # noqa: BLE001
            pass
        try:
            import covenant_teacher_queue
            out["detail"]["queue"] = _bounded(covenant_teacher_queue.waiting, 0, label="queue")
        except Exception:                                        # noqa: BLE001
            pass
        try:
            out["detail"]["healing"] = _bounded(heal_detail, None, label="healing")
        except Exception:                                        # noqa: BLE001
            out["detail"]["healing"] = None
        try:
            out.update(_repo_state())
        except Exception:                                        # noqa: BLE001
            out.update(repos=[], repos_status="unknown")
        _cache.update(t=_time.time(), body=out)
        return jsonify(out)
    return True
