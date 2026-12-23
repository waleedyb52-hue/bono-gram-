exec(open('tdb.py').read())
now=int(time.time()*1000); D=86400000
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=ARGS)
    DOCS.update({'subs/161052378':{'until':now+5*D,'at':now-25*D},'desk/161052378':{'name':'سارة'},'asks/u_b':{'n':'161052378','at':now-26*3600000},'asks/u_c':{'n':'140262312','at':now-60000},'asks/u_d':{'n':'387406184','at':now}}); VER[0]+=1
    for w,h,m in ((320,568,1),(390,844,1),(1440,810,0)):
        c,o=who(b,w,h,OWNER,mob=bool(m)); open_(o,'#subs'); o.wait_for_timeout(2300); o.evaluate("document.getElementById('askbox').scrollIntoView({block:'center'})") if m else None; o.wait_for_timeout(300); snap(o,f'e_{w}.png'); print(w,tx(o,'#asks'),'| overflow',o.evaluate('document.documentElement.scrollWidth-innerWidth')); c.close()
    c,o=who(b,390,844,OWNER,mob=True); open_(o,'#subs'); o.wait_for_timeout(900); o.click('#asks [data-id=u_c][data-do=no]'); o.wait_for_timeout(700); print('request removed',sorted(k for k in DOCS if k.startswith('asks/'))); o.click('#asks [data-n="387406184"].btn'); o.wait_for_timeout(1900); print('message by the request:',tx(o,'#sm0'),'|',tx(o,'#oc')); snap(o,'e_after.png')
    o.click('#asks [data-n="161052378"].btn'); o.wait_for_timeout(900); print('renewed',tx(o,'#sm0'),'| box hidden',o.evaluate("document.getElementById('askbox').hidden"),'|',round((DOCS['subs/161052378']['until']-now)/D,1)); c.close()
    # the month starts while the person is scrolled down on a phone
    DOCS.clear(); VER[0]+=1; c,q=who(b,390,664,SARA,mob=True); open_(q,'#plan'); q.wait_for_timeout(900); q.click('#payb'); q.wait_for_timeout(400); q.evaluate('scrollTo(0,9999)'); q.wait_for_timeout(300); n=tx(q,'#prow bdi').replace(' ',''); DOCS['subs/'+n]={'until':now+30*D,'at':1}; VER[0]+=1; q.wait_for_function("__S.phase==='num'&&__S.num==='∞'",timeout=40000); q.wait_for_timeout(2300); print('scrolled back',q.evaluate('scrollY'),tx(q,'#ph')); snap(q,'e_done.png'); c.close(); b.close()
print('LOG',bad()[:6])
