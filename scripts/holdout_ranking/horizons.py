"""3- and 12-month total returns of every stock with a forecast and its expanding daily mean. No signal is read."""
import pickle,json,csv,gzip,io,collections,hashlib,statistics as st,datetime as dt,time
import numpy as np, outcomes as O, returns as Q
S=O.S; R=__import__('os').environ['TRADING_DIR']+'/data/historical/holdout-ranking-v1/'
SR,ENDS,B,SS,CAL,pos=O.SR,O.ENDS,O.B,O.SS,O.CAL,O.pos
ids,_=pickle.load(open(S+'work/ids.pkl','rb')); DAYS=sorted(B); IX={SS[d]:i for i,d in enumerate(DAYS)}
sealed={(r['cut'],r['ticker']):r for r in csv.DictReader(gzip.open(R+'outcomes.csv.gz','rt'))}
W=json.load(open(R+'windows.json'))['windows']; CUTS=sorted(W); N=len(CUTS)
members=[r for r in csv.DictReader(gzip.open(R+'panel.csv.gz','rt'))]
have=[(r['cut'],r['ticker']) for r in members if r['status']=='forecast' and r['cut'] in W]
def successor(i,t,tags):
    """ticker of the same security among the members of cut i, or None"""
    d=DAYS[i]; c=ids.get((DAYS[i-1],t)); same=[x for x in B[d] if ids.get((d,x))==c and c]
    share=lambda x: len(set(tags)&set(B[d][x]['tags']))
    if t in same: return t
    if len(same)==1: return same[0]
    if same:
        best=max(same,key=share)
        return best if share(best) else None
    hit=[x for x in B[d] if share(x)]
    return hit[0] if len(hit)==1 else None
def outside(tags,e0,e1):
    """same rule as the sealed returns for a company that has left the index"""
    end={x:Q.live(x,e0,e1) for x in tags}; full=[Q.level(x,e1)/Q.level(x,e0)-1 for x in tags if end[x]==e1]
    if full: return st.median(full),'complete'
    limit=lambda x:(dt.date.fromisoformat(ENDS[x.split(':')[0]])-dt.timedelta(12)).isoformat()
    stop=[x for x in tags if end[x] and end[x]<limit(x)]
    if stop:
        z=max(end[x] for x in stop); return st.median([Q.level(x,z)/Q.level(x,e0)-1 for x in stop if end[x]==z]),'terminated'
    return None,'source-ended'
MEMO={}
def step(state,i):
    """(return, kind, next state) of the window of cut i; states: ('in',ticker,tags), ('out',tags), ('cash',)"""
    k=(state,i)
    if k in MEMO: return MEMO[k]
    w=W[CUTS[i]]
    if state[0]=='cash': r=(w['risk_free_return'],'cash',state)
    elif state[0]=='in':
        o=sealed.get((CUTS[i],state[1]))
        if o is None: r=(None,'no-daily-source',None)
        elif not o['total_return']: r=(None,o['rule'],None)
        else:
            v=float(o['total_return'])
            if o['rule']=='terminated': nxt=('cash',)
            else:
                s=successor(i+1,state[1],state[2]) if i+1<len(DAYS) else None
                nxt=('in',s,tuple(B[DAYS[i+1]][s]['tags'])) if s else ('out',state[2])
            r=(v,'member',nxt)
    else:
        v,how=outside(state[1],w['entry'],w['exit']); r=(v,'outside' if how=='complete' else how,('cash',) if how=='terminated' else state)
    MEMO[k]=r; return r
def chain(i,t,h):
    if i+h>N: return None,'immature',{}
    state=('in',t,tuple(B[DAYS[i]][t]['tags'])); g=1.0; c=collections.Counter()
    for k in range(i,i+h):
        v,how,state=step(state,k)
        if v is None: return None,how,c
        g*=1+v; c[how]+=1
    return g-1,'ended' if c['cash'] or c['terminated'] or state==('cash',) else 'left-index' if c['outside'] else 'member',c
def training(cut,t):
    """mean daily arithmetic total return from the first price of the record to the cut: median of the bound sources with the longest record"""
    s=cut; out=[]
    for tag in B[DAYS[IX[cut]]][t]['tags']:
        date,_,adj=SR[tag][:3]; k=int(np.searchsorted(date,s))
        if k>=len(date) or date[k]!=s: continue
        p=PP[tag]; gap=np.flatnonzero(np.diff(p[:k+1])>5); lo=int(gap[-1])+1 if len(gap) else 0
        # only pairs of consecutive sessions
        x=adj[lo:k+1]; one=np.diff(p[lo:k+1])==1; q=(x[1:]/x[:-1]-1)[one]
        out.append((len(q),float(q.mean()) if len(q) else np.nan))
    if not out: return 0,None
    n=max(a for a,_ in out); return n,float(np.median([m for a,m in out if a>=n-5])) if n else None
def places():
    PP={}
    for tag,v in SR.items(): PP[tag]=np.searchsorted(np.array(CAL),v[0])
    return PP
if __name__=="__main__":
    t0=time.time(); PP={}
    for tag,v in SR.items():
        k=np.searchsorted(np.array(CAL),v[0]); PP[tag]=k
    rows=[]; count={3:collections.Counter(),12:collections.Counter()}
    for cut,t in have:
        i=IX[cut]; n,m=training(cut,t); a,ka,_=chain(i,t,3); b,kb,_=chain(i,t,12); count[3][ka]+=1; count[12][kb]+=1
        rows.append([cut,t,n,'' if m is None or n<252 else f'{m:.8g}','' if a is None else f'{a:.6f}',ka,'' if b is None else f'{b:.6f}',kb])
    buf=io.StringIO(); w=csv.writer(buf,lineterminator='\n'); w.writerow(['cut','ticker','training_returns','training_mean','return_3m','rule_3m','return_12m','rule_12m']); w.writerows(rows); raw=buf.getvalue().encode(); gz=gzip.compress(raw,9,mtime=0)
    open(S+'work/horizons.csv.gz','wb').write(gz)
    print(len(rows),round(len(gz)/1e6,2),'MB',hashlib.sha256(gz).hexdigest()[:16],round(time.time()-t0,1),'s'); print(count)
    tr=np.array([r[2] for r in rows]); print('training returns pct',[int(np.percentile(tr,p)) for p in(0,1,5,25,50,75,100)],'under 252:',int((tr<252).sum()))
