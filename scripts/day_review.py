"""One day's review from the data branches: NIFTY, every lean, the * leans priced under each server setting on Kite's
option candles (shadow.py), and what the pages say. Used for the owner's daily "what went well and what went wrong".

    D=$(mktemp -d); for p in options-live:ol scoreboard:store site-data:site; do git fetch origin ${p%%:*}
      mkdir $D/${p##*:}; git archive origin/${p%%:*} | tar -x -C $D/${p##*:}; done
    python scripts/day_review.py $D 2026-12-30

Reads only public estimates; real fills come from the Kite connector and stay in the chat."""
import sys,json,csv,glob,os
from datetime import datetime,timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shadow as s
D,day=sys.argv[1],sys.argv[2]
d=json.load(open(f'{D}/store/live/{day}.json')); c=d['candles']
C={datetime.fromtimestamp(x['time'],timezone.utc).strftime('%H:%M'):x for x in c}; t=sorted(C)
print('NIFTY open',c[0]['open'],'high',max(x['high'] for x in c),'low',min(x['low'] for x in c),'last',c[-1]['close'],'feed',d.get('feed'),len(c),'candles; paused',d.get('paused_from'))
r=[]
for x in d['leans']:
    if x['at'] not in C: continue
    m=C[x['at']]['close']-C[t[t.index(x['at'])-1]]['close']; r.append((x['at'],x['lean'],x.get('size'),round(m,1),(m>0)==(x['lean']=='up'),x['confident'],x.get('made')))
print('leans',len(r),'right',sum(a[4] for a in r)); [print('  star',a) for a in r if a[5]]
print('times',[a[0] for a in r])
p=f'{D}/ol/candles/{day}.csv'
if os.path.exists(p):
    idx=s.index_rows(csv.DictReader(open(p)))
    for l in s.day_picks(d,idx,day): print(l['at'],l['size'],'AGAINST' if l['against'] else '',{f'otm{o}/{st}':(x and x['rs']) for (o,st),x in l['p'].items()})
    b=s.build(D+'/store',D+'/ol'); B=b['settings']
    for tr in (1,0):
      for m in s.MINS:
        k=B[s.key(m,tr,2,10)]; print('skip',tr,'min',m,'today',k['days'].get(day),'since 16 Dec',sum(v for q,v in k['days'].items() if q>='2026-12-16'),'all',k['picks'],k['rs'])
    print('15% stop today',{m:B[s.key(m,1,2,15)]['days'].get(day) for m in s.MINS},'range all 36',min(v['days'].get(day,0) for v in B.values()),max(v['days'].get(day,0) for v in B.values()))
    pub=json.load(open(D+'/site/shadow-nifty.json')); print('published to',pub['to'],all(pub['settings'][k]['rs']==B[k]['rs'] for k in B))
else: print('no option candles yet')
T=json.load(open(D+'/site/today-nifty.json')); print('call',T['date'],T['status'],T['record']['recent'][0],{k:v for k,v in T['record']['close'].items()},T['record']['days'])
N=json.load(open(D+'/site/next-nifty.json')); print('next',N['updated'],N['status'],N['live_record']['by_day'][-1])
