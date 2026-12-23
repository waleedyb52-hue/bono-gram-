import subprocess,sys,time,json,re,base64,glob
from playwright.sync_api import sync_playwright
import os
F=os.environ.get('BN_FONTS','node_modules/@fontsource')
def face(fam,d,w,sub,rng): return f"@font-face{{font-family:'{fam}';font-weight:{w};src:url(data:font/woff2;base64,{base64.b64encode(open(f'{F}/{d}/files/{d}-{sub}-{w}-normal.woff2','rb').read()).decode()}) format('woff2');unicode-range:{rng}}}"
AR,LA='U+0600-06FF,U+200C-200E,U+FB50-FDFF,U+FE70-FEFC','U+0000-00FF,U+2000-206F'
CSS='' if not os.path.isdir(F) else ''.join(face(f,d,w,s,r) for f,d,ws in (('Readex Pro','readex-pro',(200,300,400,500,600)),) for w in ws for s,r in (('arabic',AR),('latin',LA)))
PORT=int(__import__('os').environ.get('PORT','8801'))
srv=subprocess.Popen([sys.executable,'-m','http.server',str(PORT),'--bind','127.0.0.1'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1); log=[]; U=f'http://127.0.0.1:{PORT}/index.html'
# stand-in for the hosted store: latency-compensated snapshots, key order shuffled on purpose, and a hook to play "another device"
MOCK='''(()=>{const D=JSON.parse(localStorage.getItem('__db')||'{}'),L=[];window.__w=0;window.__deny=%s;const sh=v=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).reverse().map(([k,x])=>[k,sh(x)])):Array.isArray(v)?v.map(sh):v;
const snap=()=>({empty:!Object.keys(D).length,size:Object.keys(D).length,metadata:{fromCache:false,hasPendingWrites:false},docs:Object.entries(D).map(([id,v])=>({id,exists:true,metadata:{fromCache:false},data:()=>Object.freeze(sh(v))})),docChanges:()=>[]});const tell=()=>{localStorage.setItem('__db',JSON.stringify(D));L.forEach(f=>f(snap()))};
window.__remote=(id,v)=>{D[id]=v;tell()};window.__D=D;const D3={},L3=[],tell3=()=>L3.forEach(f=>f()),doc3=p=>({set:async v=>{D3[p]=JSON.parse(JSON.stringify(v));tell3()},delete:async()=>{delete D3[p];tell3()},onSnapshot:f=>{const g=()=>f({id:p.split('/').pop(),exists:p in D3,metadata:{fromCache:false},data:()=>D3[p]});L3.push(g);setTimeout(g,150);return()=>{}}}),col3=c=>({onSnapshot:f=>{const g=()=>f({docs:Object.keys(D3).filter(k=>k.startsWith(c+'/')).map(k=>({id:k.split('/').pop(),exists:true,data:()=>D3[k]})),metadata:{fromCache:false}});L3.push(g);setTimeout(g,150);return()=>{}},doc:id=>doc3(c+'/'+id)});
window.claude={use:async n=>{await new Promise(r=>setTimeout(r,120));return n==='user'?{id:async()=>'u_1',isOwner:async()=>true}:n==='downloads'?{save:async o=>{const b=new Uint8Array(await o.data.arrayBuffer());let s='';for(const x of b)s+=String.fromCharCode(x);window.__pdf=[o.filename,btoa(s)]}}:n==='db'?{doc:doc3,collection:p=>{if(!p.startsWith('data/users/'))return col3(p);window.__path=p;return{onSnapshot:(f,e)=>{L.push(f);setTimeout(()=>f(snap()),150);return()=>{}},doc:id=>({set:async v=>{if(__deny)throw{code:'invalid_argument'};await new Promise(r=>setTimeout(r,40));D[id]=JSON.parse(JSON.stringify(v));__w++;tell()}})}}}:null}};})();'''
def ctx(b,w,h,dark=False,mob=True,mock=None):
    c=b.new_context(viewport={'width':w,'height':h},device_scale_factor=2 if mob else 1,has_touch=mob,is_mobile=mob,locale='ar',color_scheme='dark' if dark else 'light'); c.route('**/fonts.googleapis.com/**',lambda r:r.fulfill(content_type='text/css',body=CSS)); c.route('**/fonts.gstatic.com/**',lambda r:r.abort()); c.route('**/favicon.ico',lambda r:r.fulfill(status=204,body=''))
    if mock: c.add_init_script(MOCK%('true' if mock=='deny' else 'false'))
    q=c.new_page(); q.on('console',lambda m:log.append((m.type,m.text))); q.on('pageerror',lambda e:log.append(('pageerror',str(e)))); q.add_init_script('window.__lab=1'); return c,q


import re
ARGS=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist']
# the scene clock runs without drawing; a frame is drawn only when a picture is taken
TICK="()=>{if(window.__S&&!window.__k)window.__k=setInterval(()=>__S.step(.05),50)}"
def open_(q,h=''): q.goto(U+h); q.wait_for_timeout(900); q.evaluate(TICK)
def snap(q,f,**k): q.evaluate("()=>{if(window.__S&&!document.documentElement.classList.contains('flat')){__S.st.fade=1;__S.step(.001);__S.render()}}"); q.wait_for_timeout(60); q.screenshot(path=f,**k)
vis=lambda q:q.evaluate("[...document.querySelectorAll('.view')].filter(v=>!v.hidden).map(v=>v.id).join()")
def untilv(q,v,t=40000): q.wait_for_function(f"!document.getElementById('v-{v}').hidden",timeout=t)
