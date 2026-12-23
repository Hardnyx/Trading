"""Lewellen characteristics of every member-month with a daily source"""
import sys; sys.argv=['x','x','sec/FACTS2']; sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
import asof,composite as C,basis_fn,pickle,json,glob,gzip,collections,bisect,math,statistics as st,datetime as dt,time
import numpy as np
from multiprocessing import get_context
S=asof.S
def month_back(day,n):
    y,m=int(day[:4]),int(day[5:7])-n
    while m<1: m+=12; y-=1
    return f'{y}-{m:02d}-31'
def price_at(tag,day):
    """last total-return level of the month, at most 10 days before its end"""
    date,rel,adj=SR[tag][:3]; k=int(np.searchsorted(date,day,side='right'))-1
    return float(adj[k]) if k>=0 and (dt.date.fromisoformat(day[:8]+'28')-dt.date.fromisoformat(date[k])).days<=10 else None
def one(job):
    c,items=job; g=((F.get(c) or {}).get('facts') or {}).get('us-gaap',{}); out=[]; memo={}
    for d,t in items:
        s=SS[d]; b=B[d][t]; key=bisect.bisect_right(FD[c],s) if c in FD else 0
        if key not in memo: memo[key]=C.characteristics(g,s)
        x=dict(memo[key]) if not memo[key].get('year_end') or C.days(memo[key]['year_end'],s)<=550 else {}
        x['mom']=None
        for tag in b['tags']:
            a,z=price_at(tag,month_back(d,12)),price_at(tag,month_back(d,1))
            if a and z: x['mom']=z/a-1; break
        n=basis_fn.shares(g,s); x['shares']=n
        if n:
            for a in (AS[d].get(t) or {}).get('splits') or []:
                if a['date']>n[0]: x['shares']=(n[0],n[1],n[2]*a['ratio'])
        out.append((d,t,x))
    return out
if __name__=='__main__':
    t0=time.time(); SR,_=pickle.load(open(S+'work/series.pkl','rb')); B,SS=pickle.load(open(S+'work/bind.pkl','rb')); W=pickle.load(open(S+'work/weights.pkl','rb')); ids,sector=pickle.load(open(S+'work/ids.pkl','rb')); F={}
    for f in sorted(glob.glob(asof.FACTS)):
        for line in gzip.open(f,'rt'): r=json.loads(line); F[r['cik']]=r
    FD={c:sorted({x['filed'] for t in (r.get('facts') or {}).get('us-gaap',{}).values() for u in t['units'].values() for x in u}) for c,r in F.items()}
    AS={d:{t:{'splits':a['splits']} for t,a in pickle.load(open(S+f'asof/{d}.pkl','rb')).items() if a} for d in B}
    print('load',round(time.time()-t0,1)); jobs=collections.defaultdict(list)
    for (d,t),c in ids.items():
        if B[d][t]['tags']: jobs[c].append((d,t))
    X=collections.defaultdict(dict)
    with get_context('fork').Pool(4) as p:
        for r in p.imap_unordered(one,list(jobs.items()),chunksize=4):
            for d,t,x in r: X[d][t]=x
    n=collections.Counter()
    for d in X:
        # float-adjusted value implied by the index weight fixes the scale of the filed share count
        q={t:math.log(B[d][t]['price']*x['shares'][2]/W[d][t]) for t,x in X[d].items() if x.get('shares') and W[d].get(t)}; cap=st.median(q.values())
        for t,x in X[d].items():
            w=W[d].get(t); own=B[d][t]['price']*x['shares'][2] if x.get('shares') else None; ref=w*math.exp(cap) if w else None
            ok=own and ref and .4<=own/ref<=3.5; x['cap']=own if ok or (own and not ref) else ref; n['filed' if ok else 'index' if ref else 'filed-unchecked' if own else 'none']+=1
            x['log_size']=math.log(x['cap']/1e6) if x['cap'] else None
            x['log_bm']=math.log(x['book']/x['cap']) if x.get('book') and x['book']>0 and x['cap'] else None
    pickle.dump(dict(X),open(S+'work/chars.pkl','wb')); print(n,round(time.time()-t0,1),'s')
