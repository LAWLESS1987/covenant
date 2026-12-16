"""PM1 -- the planets a node draws come from COVENANT_MESH, else the node-local ops/local_mesh.txt, else the
laptop's own three (2026-12-12, Lawrence: "update the planets on the app. Locally.").

  PM1.1  with neither, the default is the laptop's A, B, C on loopback (unchanged behaviour)
  PM1.2  a local file names the planets, one per line or comma separated, with comments ignored
  PM1.3  COVENANT_MESH still wins over the file
  PM1.4  an empty or unreadable file falls back to the default, never to nothing
  PM1.5  the file is gitignored, so mesh addresses never reach the repository
  PM1.6+ the page's actual JavaScript, with synthetic readings and a stand-in for WebGL
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_pc3d as P  # noqa: E402

checks = []


def check(label, ok, detail=""):
    checks.append(bool(ok))
    print("  %s %s%s" % ("ok  " if ok else "FAIL", label, ("  -- %s" % (detail,)) if detail and not ok else ""))


saved_env, saved_path = os.environ.pop("COVENANT_MESH", None), P.LOCAL_MESH
try:
    with tempfile.TemporaryDirectory() as tmp:
        f = os.path.join(tmp, "local_mesh.txt")
        P.LOCAL_MESH = f
        default = [("this PC", "127.0.0.1", p) for p in (5000, 5020, 5060)]
        check("PM1.1 with no setting and no file, the laptop's own three", P.mesh_targets() == default)
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("# the planets\nthis PC=127.0.0.1:5000\nthis PC=127.0.0.1:5020, this PC=127.0.0.1:5060\n"
                     "box-one=10.0.0.9:5080  # a fourth node\nbox-two=10.0.0.10:5100\n\n")
        got = P.mesh_targets()
        check("PM1.2 the local file names the planets, comments and blank lines ignored",
              got == default + [("box-one", "10.0.0.9", 5080), ("box-two", "10.0.0.10", 5100)], got)
        os.environ["COVENANT_MESH"] = "X=1.2.3.4:5000"
        check("PM1.3 COVENANT_MESH wins over the file", P.mesh_targets() == [("X", "1.2.3.4", 5000)])
        del os.environ["COVENANT_MESH"]
        open(f, "w").close()
        check("PM1.4a an empty file falls back to the default", P.mesh_targets() == default)
        P.LOCAL_MESH = os.path.join(tmp, "absent.txt")
        check("PM1.4b an absent file falls back to the default", P.mesh_targets() == default)
finally:
    P.LOCAL_MESH = saved_path
    if saved_env is not None:
        os.environ["COVENANT_MESH"] = saved_env

# Read .gitignore itself: the sweep runs suites in a staged copy with no .git, where `git check-ignore` cannot answer.
gi = os.path.join(HERE, ".gitignore")
if os.path.isfile(gi):
    with open(gi, encoding="utf-8") as fh:
        ignored = {line.strip() for line in fh}
    check("PM1.5 ops/local_mesh.txt is listed in .gitignore", "ops/local_mesh.txt" in ignored)
else:
    print("  NOT RUN PM1.5 -- this copy has no .gitignore (the staged sweep); it runs in a checkout")
# A slow scan can outlive its request. Deterministically interleave two roots without sleeping or reading git.
from unittest.mock import patch
seen, nested = [], {}


def interleaved(**_):
    root = os.environ["COVENANT_REPOS_HOME"]
    seen.append(root)
    if len(seen) == 1:
        nested["same"] = P._repo_state()
        with patch.dict(os.environ, {"COVENANT_REPOS_HOME": "new-root"}):
            nested["other"] = P._repo_state()
    return [{"name": root}]


with patch.dict(os.environ, {"COVENANT_REPOS_HOME": "old-root"}), patch.object(P, "repos_detail", interleaved):
    if hasattr(P, "_repo_state"):
        P._repo_state()
check("PM1.20 only a scan of the same root defers to the worker already running",
      seen == ["old-root", "new-root"] and nested["same"]["repos_status"] == "unknown"
      and nested["other"]["repos_status"] == "current" and nested["other"]["repos"] == [{"name": "new-root"}],
      nested)

# Use the page that ships. Only the GPU objects are mocked. Missing Node must not be reported as a renderer pass.
REPLAY = r"""
const vm=require('node:vm'),page=require('node:fs').readFileSync(0,'utf8');
const ctx=vm.createContext({state:null,window:{},NODE:'A',tetsu:{userData:{name:'Tetsu'}},orbs:[],myc:{},
 scene:{add(){},remove(){}},labels:{children:[],clear(){}},links:{children:[],clear(){}},
 THREE:{SphereGeometry:class {}},label:()=>({scale:{multiplyScalar(){}}})});
ctx.orbs.push(ctx.tetsu);
const engine=page.split('<script>').find(s=>s.includes('window.CovenantWorlds =')).split('</script>')[0];
vm.runInContext(engine,ctx);
ctx.CW=Object.assign(ctx.window.CovenantWorlds,{
 setMycelium(_,c){ctx.highway=c;},
 planet(_,def,color,radius){return {userData:{radius,def,color},rotation:{},traverse(){}};}
});
const source=page.slice(page.indexOf('function ago(h)'),page.indexOf('// roads:'));
const layout=vm.runInContext(source+'\n}\n(stateValue)=>{state=stateValue;layout();return orbs.filter(o=>o!==tetsu).map(o=>o.userData);}',ctx);
const observations={};
const run=(mesh,extra={})=>layout({mesh,self:{node_id:'A'},repos:Array.from({length:16},(_,i)=>({name:'repo-'+i})),...extra});
const mesh=Array.from('ABCDFGH',(node_id,i)=>({node_id,me:i===0,host:'synthetic-'+i,port:i===5?4:i,
 chain_height:1,degraded:i===1,warnings:['example']}));
const nodes=rows=>rows.filter(u=>u.kind==='node'), unique=values=>new Set(values).size;
const initial=run(mesh),near=nodes(initial).find(u=>u.detail.me);
observations['PM1.6 distinct node worlds, with the original three retained']=
 unique(nodes(initial).map(u=>u.def.name))===7 && unique(nodes(initial).map(u=>u.def.seed))===7 &&
 nodes(initial).every(u=>!('ABC'.includes(u.detail.node_id))||u.def.name===ctx.CW.NODE_WORLDS[u.detail.node_id].name);
observations['PM1.7 warning alone is not degradation, missing highway stays amber']=
 near.word==='green' && nodes(initial).find(u=>u.detail.degraded).word==='amber' && ctx.highway===0xF2B84B;
const key=u=>u.key||u.name;
near.theta=1.23;
const offline=run(mesh.map((m,i)=>i===0||i===4||i===5?{host:m.host,port:m.port,node_id:'?',down:true}:m));
const down=nodes(offline).find(u=>u.detail.host===mesh[0].host);
observations['PM1.8 two down hosts sharing a port stay separate']=unique(nodes(offline).map(key))===7;
observations['PM1.9 timeouts retain angle and moon parent, but not green health']=
 down.word==='red' && down.theta===1.23 && key(down)===key(near) &&
 ['highway','money','forum'].every(kind=>offline.find(u=>u.kind===kind).host?.userData===down);
const cold=run(mesh.slice(1));
observations['PM1.10 unlisted local node keeps its own moons']=cold.filter(u=>['highway','money','forum'].includes(u.kind)).every(u=>!!u.host);
const unknown=run(mesh,{peers:[{node_id:'other_'+(10*10)+'.invalid'}]});
observations['PM1.11 unrelated peer is not presented as the phone']=!unknown.some(u=>u.kind==='phone'&&u.detail?.peer);
const paired=run(mesh.concat({node_id:'E',host:'synthetic-phone',machine:'phone',port:9}),{detail:{phone:{last_checkin_hours:0.2}}});
observations['PM1.12 configured handset hosts the check-in moon']=paired.find(u=>u.name==='Phone').host?.userData.detail.node_id==='E';
const groups=[initial.filter(u=>!u.host&&u.kind!=='repo'),initial.filter(u=>u.host?.userData===near)];
const edge=u=>u.a*(1+u.e)+u.radius,inside=u=>u.a*(1-u.e)-u.radius;
observations['PM1.13 separate tracks at closest approach']=groups.every(g=>g.length>=3&&g.every((u,i)=>!i||inside(u)>edge(g[i-1])));
// Reproject actual orbital positions at fixed camera azimuth. Varying the phase spans a complete revolution.
function inFrame(rows,aspect){
 const camera=vm.runInContext("typeof fitCamera==='function'?fitCamera:"+
  "((_,aspect)=>({R:aspect<1?Math.min(40,21*.85/aspect):21,slope:.36,fov:50}))",ctx);
 const {R,slope,fov}=camera(vm.runInContext("typeof systemRadius==='number'?systemRadius:0",ctx),aspect,.70);
 const B=Math.hypot(1,slope),T=Math.tan(fov*Math.PI/360);
 return rows.filter(u=>!u.host).every(u=>{
  for(let j=0;j<360;j++){
   const t=j*Math.PI/180,r=u.a*(1-u.e*u.e)/(1+u.e*Math.cos(t-u.peri));
   const x=r*Math.cos(t),y=r*Math.sin(t-u.node)*Math.sin(u.inc),z=r*Math.sin(t);
   const depth=R*B-(slope*y+z)/B,vertical=(y-slope*z)/B;
   if(!(depth>.1 && Math.abs(x)+u.radius<depth*T*aspect && Math.abs(vertical)+u.radius<depth*T))return false;
  } return true;
 });
}
const populated=run(mesh);
observations['PM1.14 planets and repository belt fit landscape and portrait']=[1536/794,4/3,9/16].every(a=>inFrame(populated,a));
const unread=run(mesh,{detail:{highway:{case:'present'}}});
observations['PM1.15 highway follows red and clear readings']=ctx.highway===0xFF6B6B &&
 run(mesh,{detail:{highway:{case:'absent'}}}).find(u=>u.kind==='highway').word==='green' && ctx.highway===0x46E3A0;
const decide=page.includes("function tagSlot(") ?
  vm.runInContext("("+page.slice(page.indexOf("function tagSlot("),page.indexOf("// end tagSlot"))+")",ctx) : null;
const obstacle={x:150,y:100,half:70,h:22};
observations['PM1.16 a blocked upper tag goes below its planet']=!!decide &&
  decide(150,140,55,40,300,320,[obstacle],false)?.y===180;
observations['PM1.17 a full view defers crowded tags but keeps the explicit labels option']=!!decide &&
  !decide(150,115,55,40,300,230,[{...obstacle,h:220}],false) &&
  !!decide(150,115,55,40,300,230,[{...obstacle,h:220}],true);
const belt=(repos_status)=>run(mesh,{repos_status,repos_as_of:123,repos:[{name:'fixture',dirty:0,ahead:0}]}).find(u=>u.kind==='repo');
const before=belt('current');before.theta=2.4;
const retained=belt('last_known'),fresh=belt('current');
observations['PM1.18 a late refresh shows amber with the same orbit and a last-known label']=
 retained.word==='amber' && retained.theta===2.4 && retained.sub.includes('last known');
observations['PM1.19 a completed scan restores the measured color and clears the stale label']=
 fresh.word==='green' && fresh.theta===2.4 && !fresh.sub.includes('last known');
console.log(JSON.stringify(observations));
"""
node = shutil.which("node")
if node:
    replay = subprocess.run([node, "-e", REPLAY], input=P.PAGE, capture_output=True, encoding="utf-8", timeout=20)
    if replay.returncode:
        check("PM1 renderer replay completed", False, replay.stderr[-1000:])
    else:
        for label, result in json.loads(replay.stdout).items():
            check(label, result)
else:
    print("  NOT RUN PM1 renderer replay -- Node.js is not installed")
print("PM1: %d/%d passed" % (sum(checks), len(checks)))
sys.exit(0 if all(checks) else 1)
