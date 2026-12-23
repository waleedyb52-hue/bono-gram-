exec(open('tdb.py').read())
now=int(time.time()*1000)
DOCS.update({'talk/u_sara':{'name':'سارة','items':[{'id':'aaaa1','crop':'إثيوبيا جوجي مغسول','roaster':'محمصة الحي','m':'v60','g':'ode2','x':13,'dose':15,'out':250,'temp':93,'time':190,'stars':4,'note':'حموضة ليمون وياسمين.','at':now-3600e3}],'likes':[]},
 'talk/u_b':{'name':'Abdullah القحطاني الطويل جدا','items':[{'id':'bbbb1','crop':'اثيوبيا جوجي مغسول','roaster':'محمصة الحي','m':'v60','g':'c40','x':24,'dose':16,'out':260,'time':200,'stars':5,'note':'أحلى كوب جربته هالشهر','at':now},{'id':'bbbb2','crop':'كولومبيا هويلا','roaster':'','m':'esp','g':'df64v','x':16.5,'dose':18,'out':38,'time':29,'stars':3,'note':'','at':now}],'likes':['u_sara/aaaa1']},
 'talk/u_c':{'name':'<b>hack</b>','items':[{'id':'cccc1','crop':'كينيا '+'ا'*60,'m':'v60','g':'nope','gn':'Hario Skerton','xs':'7 clicks','note':'x'*400,'at':now},{'id':'BAD','crop':'x'},'junk'],'likes':'no'}}); VER[0]+=1
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=ARGS)
    for w,h in ((320,568),(390,844),(1440,810)):
        c,q=who(b,w,h,OWNER,mob=w<900); open_(q,'#talk'); q.wait_for_timeout(1500); snap(q,f'k_top_{w}.png')
        print(w,'crops:',tx(q,'#crops'),'| overflow',q.evaluate('document.documentElement.scrollWidth-innerWidth'))
        q.click('#crops .crop >> nth=0'); q.wait_for_timeout(1600); snap(q,f'k_open_{w}.png'); print('  merged crop:',tx(q,'#rsub'))
        q.click('#crops .crop >> text=كينيا'); q.wait_for_timeout(700); print('  unlisted card:',tx(q,'#recs .rc >> nth=0')[:160]); print('  overflow',q.evaluate('document.documentElement.scrollWidth-innerWidth')); c.close()
    b.close()
print('ERRORS',bad()[:5])
