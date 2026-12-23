"""index weight of every member at every cut, from the schedule of the index fund that lists most members"""
import pickle,collections,statistics as st,sys,math
S=__import__('os').environ['HOLDOUT_DIR']+'/'
def main():
    filed=pickle.load(open(S+'work/filed.pkl','rb')); m=pickle.load(open(S+'work/match.pkl','rb')); B,SS=pickle.load(open(S+'work/bind.pkl','rb')); W={}; days=sorted(m); info={}
    for d in days:
        by=collections.defaultdict(list)
        for r in filed.get(d,[]): by[r[0]].append(r)
        G=collections.defaultdict(dict)
        for t,r in m[d][1].items():
            if not r.get('filed'): continue
            for n,c,p,e,f,full,sh,val,si,k,ids in by[r['n']]:
                if abs(p/r['filed']-1)<=1.2*(e+r['err'])+.0004 and (c==r['c'] or not c or not r['c']): G[(f,si,k)][t]=max(val,G[(f,si,k)].get(t,0))
        if not G: continue
        # the S&P 500 schedule is the section with most members; the other schedules are rescaled to it and the
        # median value wins, so a row misread in one report cannot move a weight
        g=max(G,key=lambda x:(len(G[x])//5,sum(G[x].values()))); est={t:[v] for t,v in G[g].items()}; used=1
        for h in G:
            common=[t for t in G[h] if t in G[g]]
            if h==g or len(common)<250: continue
            r=sorted(math.log(G[g][t]/G[h][t]) for t in common); k=st.median(r); spread=st.median(abs(x-k) for x in r)
            if spread>.05: continue
            used+=1
            for t,v in G[h].items(): est.setdefault(t,[]).append(v*math.exp(k))
        base={t:st.median(v) for t,v in est.items()}; filled=used
        W[d]=base; info[d]=(g,len(G[g]),filled,len(m[d][1])-len(base))
    for i,d in enumerate(days):
        if d not in W:
            p=days[i-1]; W[d]={t:W[p][t]*B[d][t]['price']/B[p][t]['price'] for t in B[d] if t in W[p] and B[p].get(t) and B[d][t]['price']>0}; info[d]=('carried from '+p,len(W[d]),0,len(B[d])-len(W[d]))
    for d in days:
        s=sum(W[d].values()); W[d]={t:v/s for t,v in W[d].items()}
    pickle.dump(W,open(S+'work/weights.pkl','wb'))
    for d in days[::11]+['2019-05-31','2019-07-31']: print(d,info[d],[(t,round(w,4)) for t,w in sorted(W[d].items(),key=lambda x:-x[1])[:5]])
    print('schedules per date',collections.Counter(x[2] for x in info.values()),'dates with one',[d for d,x in info.items() if x[2]==1][:20]); print('members without weight',sum(x[3] for x in info.values()),collections.Counter(x[0][0] for x in info.values()),min(x[1] for x in info.values()))
main()
