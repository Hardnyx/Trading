import sys; sys.argv=['x','x',sys.argv[1]]; sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
import asof,time,pickle,collections,gzip,json,re,math,bisect
from multiprocessing import get_context
S=asof.S
from match import sim
from filed_prices import norm
t0=time.time(); asof.load(); W=pickle.load(open(S+'work/wiki-lists.pkl','rb')); K=pickle.load(open(S+'work/cik.pkl','rb')); fin=pickle.load(open(S+'work/cik-final.pkl','rb')); forms=pickle.load(open(S+'work/fsds.pkl','rb'))['forms']
B,SS,F,DAYS=asof.B,asof.SS,asof.F,asof.DAYS
cik=pickle.load(open(S+'work/cik-v2.pkl','rb'))
sector={}; nosec=collections.Counter(); SIC=pickle.load(open(S+'work/sic.pkl','rb'))
prev={}
for d in DAYS:
    for t,b in B[d].items():
        w=W[d].get(t) or next((W[d].get(x) for x in (t.replace('.','-'),t.replace('.','')) if W[d].get(x)),None)
        g=asof.GICS.get(w[0]) if w else None
        g=g or prev.get(b['sid'])
        if not g: nosec[t]+=1
        prev[b['sid']]=g; sector[(d,t)]=g
for d in reversed(DAYS):
    for t,b in B[d].items():
        if not sector[(d,t)]: sector[(d,t)]=prev.get(b['sid'])
        else: prev[b['sid']]=sector[(d,t)]
n6798=0
for k in sector:
    if SIC.get(cik.get(k))=='6798' and sector[k]!='Inmobiliario': sector[k]='Inmobiliario'; n6798+=1
print('REIT before the 2016 sector split',n6798)
print('no sector',nosec.most_common(20),sum(v is None for v in sector.values()))
pickle.dump((cik,sector),open(S+'work/ids.pkl','wb'))
jobs=collections.defaultdict(list)
for (d,t),c in cik.items(): jobs[c].append((d,t,sector[(d,t)]))
jobs=[(c,sorted(v)) for c,v in jobs.items()]; jobs.sort(key=lambda x:-len(x[1])); print('jobs',len(jobs),sum(len(j[1]) for j in jobs),round(time.time()-t0,1),'s')
out=collections.defaultdict(dict); errs=collections.Counter()
with get_context('fork').Pool(4) as p:
    for r in p.imap_unordered(asof.one,jobs,chunksize=2):
        for d,t,a,e in r:
            out[d][t]=a
            for x in e: errs[re.sub(r'^[^:]*: ','',x)[:60]]+=1
print('built',sum(len(v) for v in out.values()),round(time.time()-t0,1),'s',errs.most_common(12))
from first_cut_snapshot import future_leaks,known_at_cut
lk=collections.Counter()
for d,v in out.items():
    for t,a in v.items():
        if a:
            known_at_cut(a,SS[d])
            for x in future_leaks(a,SS[d]): lk[str(x)[:40]]+=1
print('leaks',lk.most_common(5),'no asset',sum(a is None for v in out.values() for a in v.values()))
import os; os.makedirs(S+'asof',exist_ok=True)
for d,v in out.items(): pickle.dump(v,open(S+f'asof/{d}.pkl','wb'),protocol=5)
print('written',round(time.time()-t0,1),'s')
