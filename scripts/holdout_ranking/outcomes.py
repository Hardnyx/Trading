"""total return of every bound member-month from the close after the cut to the close after the next cut (no signal is read here)"""
import pickle,collections,bisect,sys,statistics as st,datetime as dt
import numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'
SR,ENDS=pickle.load(open(S+'work/series.pkl','rb')); B,SS=pickle.load(open(S+'work/bind.pkl','rb')); DAYS=sorted(B); CAL=list(SR['yahoo:SPY'][0]); pos={d:i for i,d in enumerate(CAL)}
def level(tag,day):
    date,rel,adj=SR[tag][:3]; k=int(np.searchsorted(date,day)); return float(adj[k]) if k<len(date) and date[k]==day else None
def last(tag): return str(SR[tag][0][-1])
def outcome(tags,e0,e1):
    full=[(t,level(t,e1)/level(t,e0)-1) for t in tags if level(t,e0) and level(t,e1)]
    if full: return 'complete',full
    live=[t for t in tags if level(t,e0)]
    ended=[t for t in live if e0<=last(t)<e1 and last(t)<(dt.date.fromisoformat(ENDS[t.split(':')[0]])-dt.timedelta(6)).isoformat()]
    if ended:
        z=max(last(t) for t in ended); return 'terminated',[(t,level(t,last(t))/level(t,e0)-1) for t in ended if last(t)==z]
    if live: return 'source-ended',[]
    return 'no-entry',[]
def windows(shift):
    for i in range(len(DAYS)-1):
        a,b=pos[SS[DAYS[i]]]+shift,pos[SS[DAYS[i+1]]]+shift; yield DAYS[i],DAYS[i+1],CAL[a],CAL[b]
if __name__=='__main__':
    n=collections.Counter(); term=[]; dis=[]; src=[]; noe=[]; nx=collections.Counter()
    for d,nxt,e0,e1 in windows(1):
        for t,b in B[d].items():
            if not b['tags']: continue
            k,v=outcome(b['tags'],e0,e1); n[k]+=1
            if k=='terminated': term.append((d,t,b['tags'],[last(x) for x,_ in v],round(v[0][1],3),e0,e1,'still member' if t in B[nxt] else ''))
            if k in('source-ended','no-entry'): src.append((d,t,k,b['tags'],[last(x) for x in b['tags']],'still member' if t in B[nxt] else ''))
            nx[min(len(v),5)]+=k=='complete'
            if k=='complete' and len(v)>1:
                r=[x for _,x in v]; m=st.median(r)
                if max(abs(x-m) for x in r)>.01 or abs(r[0]-m)>.004: dis.append((round(max(abs(x-m) for x in r),3),round(abs(r[0]-m),4),d,t,[(a,round(x,4)) for a,x in v]))
    print(n,'sources per return',sorted(nx.items())); print('terminated',len(term)); [print(x) for x in term if x[-1] or abs(x[4])>.12]
    print('ended',len(src)); [print(x) for x in src[:60]]
    print('disagree',len(dis),'first source off median',sum(x[1]>.004 for x in dis)); pickle.dump(dis,open(S+'work/dis.pkl','wb'))
    for x in sorted(dis,key=lambda z:-z[1])[:45]: print(x)
