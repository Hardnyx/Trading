"""daily source of every member-month: price-verified at the cut, or carried by continuity from a neighbouring month"""
import pickle,json,collections,sys,bisect
import pandas as pd, numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'
sys.path.insert(0,S+'work'); from match import foreign
ORDER=['yahoo','wiki','tsa','jake','hans','joe','qks','jack','moon']
def series():
    """per tag: dates, rel (split-consistent close), adj, div in the rel basis, splits [(date,ratio)]"""
    out={}; ends={}
    for k in ORDER:
        d=pd.read_pickle(S+f'work/src-{k}.pkl').sort_values(['sym','date'],kind='stable'); ends[k]=str(d.date.max())
        for s,g in d.groupby('sym',sort=False):
            date=g.date.to_numpy(object).astype(str); close=g.close.to_numpy(float); adj=g.adj.to_numpy(float)
            split=g['split'].fillna(1).to_numpy(float) if 'split' in g else np.ones(len(g)); split=np.where(split>0,split,1.0)
            if k in('wiki','tsa'): cum=np.cumprod(split); rel=close*cum
            else: cum=None; rel=close
            if k=='yahoo' or k in('jake','joe'): div=np.nan_to_num(g['div'].to_numpy(float))
            elif k=='wiki': div=np.nan_to_num(g['div'].to_numpy(float))*cum
            else:
                r=adj/rel; q=np.ones(len(g)); q[1:]=1-r[:-1]/r[1:]; div=np.zeros(len(g)); div[1:]=np.where(q[1:]>2e-4,rel[:-1]*q[1:],0.)
            out[f'{k}:{s}']=(date,rel,adj,div,[(str(a),float(b)) for a,b in zip(date[split!=1],split[split!=1])] if 'split' in g else None)
    return out,ends
def main():
    m=pickle.load(open(S+'work/match.pkl','rb')); sr,ends=series(); pickle.dump((sr,ends),open(S+'work/series.pkl','wb'),protocol=5); print(len(sr),ends)
    ok=collections.defaultdict(dict); days=sorted(m)      # sid -> day -> tags whose price equals the filed one
    for d in days:
        for t,r in m[d][1].items():
            f=r.get('filed'); tol=1.2*(r.get('err') or 0)+(.0100 if r['status']=='verified' else 0)
            ok[r['sid']][d]=[k for k,p in r['cand'].items() if r['status']=='verified' and abs(p/f-1)<=tol and not(t=='JCI' and d<'2016-09-02') and not foreign(t,k,d)]
    B={}; how=collections.Counter(); left=collections.defaultdict(list)
    for i,d in enumerate(days):
        s,o=m[d]; B[d]={}
        for t,r in o.items():
            sid=r['sid']; tags=sorted(ok[sid][d],key=lambda x:ORDER.index(x.split(':')[0])); kind='verified'; price=None
            if tags: price=r['cand'][tags[0]]
            elif t=='JCI' and d<'2016-09-02': kind='monthly'   # every daily series under JCI is Tyco's before the merger
            else:
                near=[]
                for step in(1,2,3):
                    for j in(i-step,i+step):
                        if 0<=j<len(days): near+=[x for x in ok[sid].get(days[j],[]) if x not in near and not foreign(t,x,d)]
                for x in sorted(near,key=lambda x:ORDER.index(x.split(':')[0])):
                    date,rel=sr[x][:2]; k=np.searchsorted(date,s)
                    if k>=len(date) or date[k]!=s: continue
                    p=r['cand'].get(x); f=r.get('filed')
                    # without a filed price the neighbouring months carry the identity; with one, the levels must be close
                    if f is None or (p and abs(p/f-1)<=.03): tags.append(x)
                kind='continuity' if tags else 'constant-basis'
                if tags: price=r['cand'][tags[0]]
                elif r.get('filed'):
                    # provider split factor missing or duplicated: same constant ratio to the filed price in neighbouring months
                    for x,p in r['cand'].items():
                        rt=[m[days[j]][1][u]['cand'].get(x,0)/m[days[j]][1][u]['filed'] for j in range(max(0,i-3),min(len(days),i+4)) for u in m[days[j]][1] if m[days[j]][1][u]['sid']==sid and m[days[j]][1][u].get('filed')]
                        same=[q for q in rt if q and abs(q/(p/r['filed'])-1)<=.004]
                        if len(same)>=3 and any(x in v for v in ok[sid].values()) : tags.append(x); price=r['filed']
                    if not tags:
                        for x,p in r['cand'].items():
                            if t in('TECH',) and abs(p/r['filed']*4-1)<.004: tags.append(x); price=r['filed']
            if not tags: kind='monthly' if r.get('filed') else 'none'; left[t].append(d)
            how[kind]+=1; B[d][t]={'sid':sid,'tags':tags,'price':float(price if price is not None else r.get('filed') or np.nan),'kind':kind,'filed':r.get('filed'),'name':r.get('name'),'n':r.get('n')}
    pickle.dump((B,{d:m[d][0] for d in days}),open(S+'work/bind.pkl','wb')); print(how); print([(d,t,v['kind'],v['tags'][:3],round(v['price'],2),v['filed'] and round(v['filed'],2)) for d in days for t,v in B[d].items() if v['kind'] in('continuity','constant-basis') and d not in('2019-05-31','2019-07-31')]); print(sorted(((t,len(v),v[0],v[-1]) for t,v in left.items()),key=lambda x:-x[1]))
if __name__=='__main__': main()
