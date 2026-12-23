exec(open('tdb.py').read())
import re
OM={'id':'u_omar','level':'view'}
def pickg(q,v60=None,esp=None):
    open_(q,'#grinder'); q.wait_for_timeout(700)
    if v60: q.select_option('#sg',v60)
    if esp: q.select_option('#sge',esp)
    q.wait_for_timeout(300)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=ARGS)
    # Sara uses a Fellow Ode Gen 2 and posts a V60 recipe and an espresso recipe
    c,s=who(b,390,844,SARA,mob=True); pickg(s,'ode2','df64v'); open_(s,'#talk'); s.wait_for_timeout(1200)
    print('empty:',tx(s,'#tnone'),'| status:',tx(s,'#tstat'))
    snap(s,'k_empty_390.png',full_page=True)
    s.fill('#tc','إثيوبيا جوجي مغسول'); s.fill('#tr','محمصة الحي'); print('form grinder default:',s.eval_on_selector('#tg','e=>e.value'),'placeholder',s.get_attribute('#tx','placeholder'))
    s.fill('#tx','5.1'); s.fill('#td','15'); s.fill('#to','250'); s.fill('#tt','3:10'); s.fill('#th','93'); s.click('#tst [data-s="4"]'); s.fill('#tn','حموضة ليمون وياسمين.\nاطحن أنعم شوي إذا الماء عسر.'); s.fill('#tw','سارة')
    s.click('#tsend'); s.wait_for_timeout(900); print('after post:',tx(s,'#rm'),'| doc:',json.dumps(DOCS.get('talk/u_sara'),ensure_ascii=False)[:400])
    # validation
    s.fill('#tc','كولومبيا'); s.fill('#tx','99'); s.click('#tsend'); s.wait_for_timeout(300); print('bad number:',tx(s,'#tm'))
    s.click('#tmth [data-m=esp]'); s.fill('#tx','16'); s.fill('#td','18'); s.fill('#to','40'); s.fill('#tt','30'); s.fill('#tn','<img src=x onerror=alert(1)> شوكولاتة'); s.click('#tsend'); s.wait_for_timeout(900); print('esp post:',tx(s,'#rm'))
    print('crops:',tx(s,'#crops'))
    snap(s,'k_sara_390.png',full_page=True); c.close()
    # the owner uses a DF54 for V60 and a DF54 for espresso: sees both converted
    c,o=who(b,1440,810,OWNER); pickg(o,'df54','df54'); open_(o,'#talk'); o.wait_for_timeout(1200)
    print('owner crops:',tx(o,'#crops'))
    o.click('#crops .crop >> nth=1'); o.wait_for_timeout(700); print('opened:',tx(o,'#rh'),'|',tx(o,'#rsub'))
    print('card:',tx(o,'#recs .rc >> nth=0'))
    M=lambda js: o.evaluate(js)
    exp=M("(()=>{const A=BnModel.GR.find(g=>g.id==='ode2'),B=BnModel.GR[0];const x=A.p('5.1');return B.f(BnModel.u2x(B,BnModel.x2u(A,x)))})()"); print('expected V60 on DF54:',exp)
    print('xss check: img tags in recs =',o.evaluate("document.querySelectorAll('#recs img').length"), '| alert fired?', any('alert' in str(l) for l in log))
    o.click('#recs [data-do=like] >> nth=0'); o.wait_for_timeout(700); print('likes doc:',DOCS.get('talk/u_owner')); print('card after like:',tx(o,'#recs .rc >> nth=0 >> .ra'))
    snap(o,'k_owner_1440.png'); o.evaluate("document.getElementById('rbox').scrollIntoView()"); o.wait_for_timeout(400); snap(o,'k_owner_1440_b.png')
    # converter
    o.select_option('#cg','c40'); o.fill('#cx','22'); o.wait_for_timeout(500); print('converter C40 22 ->',tx(o,'#cy'),'|',tx(o,'#cnote'))
    o.evaluate("document.getElementById('cvbox').scrollIntoView({block:'center'})"); o.wait_for_timeout(500); snap(o,'k_conv_1440.png')
    # adopt the V60 recipe
    o.click('#crops .crop >> text=إثيوبيا'); o.wait_for_timeout(500); o.click('#recs [data-do=use] >> nth=0'); o.wait_for_timeout(1500); print('after adopt view:',vis(o),'| number:',tx(o,'#hnum'),'| msg:',tx(o,'#mhome'), '| title:',tx(o,'#wtxt'))
    snap(o,'k_adopt_1440.png')
    # owner hides the espresso recipe
    open_(o,'#talk'); o.wait_for_timeout(900); o.click('#crops .crop >> text=كولومبيا'); o.wait_for_timeout(400); o.click('#recs [data-do=hide]'); o.wait_for_timeout(200); print('armed:',tx(o,'#recs [data-do=hide]')); o.click('#recs [data-do=hide]'); o.wait_for_timeout(800); print('after hide:',tx(o,'#rm'),'| sara items:',len(DOCS['talk/u_sara']['items']))
    c.close()
    # a view-only visitor cannot post; and a forged doc is rejected by the rules
    c,v=who(b,390,844,OM,mob=True); open_(v,'#talk'); v.wait_for_timeout(1200); v.fill('#tc','تجربة'); v.fill('#tx','20'); v.click('#tsend'); v.wait_for_timeout(700); print('viewer post:',tx(v,'#tm'),'| doc exists:', 'talk/u_omar' in DOCS)
    r=v.evaluate("(async()=>{const db=await claude.use('db');try{await db.doc('talk/u_sara').set({name:'x',items:[],likes:[]});return 'WROTE'}catch(e){return 'refused'}})()"); print('viewer writes Sara doc:',r)
    c.close()
    c,s=who(b,390,844,SARA,mob=True); open_(s,'#talk'); s.wait_for_timeout(1000)
    r=s.evaluate("(async()=>{const db=await claude.use('db');try{await db.doc('talk/u_owner').set({name:'x',items:[],likes:[]});return 'WROTE'}catch(e){return 'refused'}})()"); print('Sara writes owner doc:',r)
    s.click('#crops .crop >> nth=0'); s.wait_for_timeout(700); print('sara own card actions:',tx(s,'#recs .rc >> nth=0 >> .ra'))
    s.click('#recs [data-do=edit] >> nth=0'); s.wait_for_timeout(500); print('edit form:',tx(s,'#fh'),s.input_value('#tx'),s.input_value('#tt')); s.fill('#tx','5.2'); s.click('#tsend'); s.wait_for_timeout(900); print('edited:',tx(s,'#rm'),DOCS['talk/u_sara']['items'][0]['x'], len(DOCS['talk/u_sara']['items']))
    snap(s,'k_sara_after_390.png',full_page=True)
    print('overflow', s.evaluate('document.documentElement.scrollWidth-innerWidth')); c.close(); b.close()
print('ERRORS',bad()[:8])
