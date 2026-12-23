# a small stand-in for the hosted store: documents by path, live updates, and the same access rules that get declared
import http.server,threading,json,os,sys,time,base64,urllib.parse
from playwright.sync_api import sync_playwright
exec(open('tb.py').read().split("PORT=int(")[0])
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']
PORT=int(os.environ.get('PORT','8821')); U=f'http://127.0.0.1:{PORT}/index.html'; log=[]; RULES=json.load(open('rules.json')); LV={'view':0,'interact':1,'admin':2,'owner':3,'self':9}
DOCS={}; VER=[0]; LOCK=threading.Lock(); SLOW=[0]
def level(path,uid,act):
    seg=path.split('/'); rules=RULES+[{'path':'data/users/{self}','read':'interact','write':'interact'}]; best=None; private=False; own=None
    for r in rules:
        q=r['path'].split('/'); n=len(q)
        if q[-1]=='{self}':
            if seg[:n-1]==q[:-1] and len(seg)>=n:
                if seg[n-1]==uid: own=r
                else: private=not any(x['path']=='/'.join(q[:-1]) for x in RULES)
        elif seg[:n]==q and (best is None or n>len(best['path'].split('/'))): best=r
    if private: return 9
    d={'read':'view','write':'interact'}[act]; a=LV[best.get(act,d)] if best else LV[d]
    return min(a,LV[own.get(act,d)]) if own else a
can=lambda path,uid,lv,act:LV[lv]>=level(path,uid,act)
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(s,*a): pass
    def out(s,o): b=json.dumps(o).encode(); s.send_response(200); s.send_header('Content-Type','application/json'); s.send_header('Cache-Control','no-store'); s.send_header('Content-Length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_GET(s):
        if not s.path.startswith('/__db'): return super().do_GET()
        q=dict(urllib.parse.parse_qsl(urllib.parse.urlparse(s.path).query))
        with LOCK: s.out({'v':VER[0],**({} if int(q['v'])==VER[0] else {'docs':{k:v for k,v in DOCS.items() if can(k,q['u'],q['l'],'read')}})})
    def do_POST(s):
        o=json.loads(s.rfile.read(int(s.headers['Content-Length']))); time.sleep(SLOW[0])
        if not can(o['path'],o['u'],o['l'],'write'): return s.out({'code':'invalid_argument'})
        with LOCK:
            if o['op']=='set': DOCS[o['path']]=o['data']
            else: DOCS.pop(o['path'],None)
            VER[0]+=1
        s.out({'ok':1})
srv=http.server.ThreadingHTTPServer(('127.0.0.1',PORT),H); srv.daemon_threads=True; threading.Thread(target=srv.serve_forever,daemon=True).start()
JS='''(()=>{const me=%s;const R=Date;let k=+(localStorage.getItem('__skew')||0);class D2 extends R{constructor(...a){a.length?super(...a):super(R.now()+k)}static now(){return R.now()+k}}window.Date=D2;window.__skew=v=>{k=v;localStorage.setItem('__skew',v)};window.__w=0;window.__lab=1;if(!me)return;
let V=-1,D=null;const L=[],cp=o=>JSON.parse(JSON.stringify(o)),last=p=>p.split('/').pop(),one=p=>({id:last(p),exists:p in D,metadata:{fromCache:false,hasPendingWrites:false},data:()=>p in D?Object.freeze(cp(D[p])):undefined}),many=c=>{const n=c.split('/').length+1,docs=Object.keys(D).filter(q=>q.startsWith(c+'/')&&q.split('/').length===n).sort().map(one);return{docs,size:docs.length,empty:!docs.length,metadata:{fromCache:false,hasPendingWrites:false},docChanges:()=>[]}};
const hear=(p,mk,f)=>{const l={p,s:null,go(){if(!D)return;const x=JSON.stringify(Object.entries(D).filter(([q])=>q===p||q.startsWith(p+'/')));if(x===l.s)return;l.s=x;f(mk(p))}};L.push(l);setTimeout(()=>l.go(),30);return()=>{L.splice(L.indexOf(l),1)}};const tell=()=>L.slice().forEach(l=>l.go());
const poll=async()=>{try{const r=await(await fetch('/__db?u='+me.id+'&l='+me.level+'&v='+V)).json();if(r.docs){V=r.v;D=r.docs;tell()}}catch{}setTimeout(poll,110)};poll();
const send=async(op,path,data)=>{if(path.split('/').length%%2)throw new TypeError('odd path '+path);const r=await(await fetch('/__db',{method:'POST',body:JSON.stringify({op,path,data,u:me.id,l:me.level})})).json();if(r.code)throw r;__w++;if(D){op==='set'?D[path]=cp(data):delete D[path];tell()}};
const doc=p=>{if(p.split('/').length%%2)throw new TypeError('document path needs an even number of segments: '+p);return{id:last(p),path:p,set:v=>send('set',p,v),delete:()=>send('delete',p),onSnapshot:(f,e)=>hear(p,one,f)}},collection=p=>{if(!(p.split('/').length%%2))throw new TypeError('collection path needs an odd number of segments: '+p);return{path:p,doc:id=>doc(p+'/'+id),onSnapshot:(f,e)=>hear(p,many,f)}};
window.claude={use:async n=>{await new Promise(r=>setTimeout(r,me.wait||120));return n==='user'?{id:async()=>me.noid?null:me.id,isOwner:async()=>me.level==='owner',can:async()=>me.level!=='view'}:n==='downloads'?{save:async o=>{window.__pdf=[o.filename]}}:n==='db'&&!me.nodb?{doc,collection}:null}};})();'''
def who(b,w,h,me,mob=False,reduced=False,frame=None):
    c=b.new_context(viewport={'width':w,'height':h},device_scale_factor=2 if mob else 1,has_touch=mob,is_mobile=mob,locale='ar',**({'reduced_motion':'reduce'} if reduced else {})); c.route('**/fonts.googleapis.com/**',lambda r:r.fulfill(content_type='text/css',body=CSS)); c.route('**/fonts.gstatic.com/**',lambda r:r.abort()); c.route('**/favicon.ico',lambda r:r.fulfill(status=204,body='')); c.grant_permissions(['clipboard-read','clipboard-write'])
    c.add_init_script(JS%json.dumps(me)); q=c.new_page(); n=(me or {}).get('id','out'); q.on('console',lambda m:log.append((n,m.type,m.text))); q.on('pageerror',lambda e:log.append((n,'pageerror',str(e)))); q.set_default_timeout(60000); return c,q
OWNER={'id':'u_owner','level':'owner'}; SARA={'id':'u_sara','level':'interact'}; OMAR={'id':'u_omar','level':'view'}
TICK="()=>{if(window.__S&&!window.__k)window.__k=setInterval(()=>__S.step(.05),50)}"
def open_(q,h=''): q.goto(U+h); q.wait_for_timeout(1000); q.evaluate(TICK)
def snap(q,f,**k): q.evaluate("()=>{if(window.__S&&!document.documentElement.classList.contains('flat')){__S.st.fade=1;__S.step(.001);__S.render()}}"); q.wait_for_timeout(60); q.screenshot(path=f,**k)
vis=lambda q:q.evaluate("[...document.querySelectorAll('.view')].filter(v=>!v.hidden).map(v=>v.id.slice(2)).join()")
def untilv(q,v,t=40000): q.wait_for_function(f"!document.getElementById('v-{v}').hidden",timeout=t)
cls=lambda q:q.evaluate("document.documentElement.className"); tx=lambda q,s:q.inner_text(s).replace('\n',' ').replace('\u00a0',' ').strip()
bad=lambda:[l for l in log if l[1] in('error','pageerror')]
