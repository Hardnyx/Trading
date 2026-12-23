"""price of every security on every fund date: value/shares, scale fixed locally, consensus by name"""
import pickle,re,collections,math,statistics as st,unicodedata
S=__import__('os').environ['HOLDOUT_DIR']+'/'
DROP=set('inc incorporated corp corporation co company companies cos the plc ltd limited sa nv ag n v s a lp llc trust reit group holdings holding hldgs grp intl common stock class cl shares ord new com usd of and & adr'.split())
def norm(n):
    n=unicodedata.normalize('NFKD',n).encode('ascii','ignore').decode().lower()
    n=re.sub(r'\((?:[a-z]{1,2}|\d{1,2}|the)(?:\s*,\s*(?:[a-z]{1,2}|\d{1,2}))*\)',' ',n)
    n=re.sub(r"[*†‡§@#^+]|\bclass [a-z]\b|\bcl(?:ass)?\.? ?[a-z]\b|,? ?series [a-z]\b",' ',n)
    cls=re.search(r"\b(?:class|cl\.?|series) ?([a-z])\b",n)
    n=re.sub(r"[’'`]",'',n); n=re.sub(r'[^a-z0-9& ]',' ',n)
    t=[w for w in n.split() if w not in DROP]
    return ' '.join(t)
def share_class(n):
    m=re.search(r"\b(?:class|cl\.?|series|ser)[ .]*[\"“']?([a-z])\b",n.lower()) or re.search(r"[\"“']([a-z])[\"”']",n.lower())
    return m.group(1) if m else ''
if __name__=='__main__':
    R=pickle.load(open(S+'work/schedules.pkl','rb')); out=collections.defaultdict(list)
    for r in R:
        np_=r['form'].startswith('NPORT')
        for si,sec in enumerate(r['sections']):
            ratio=[x[2]/x[1] for x in sec]
            for i,x in enumerate(sec):
                if np_: scale=1; err=0.005/x[2]
                else:
                    w=ratio[max(0,i-20):i+21]; scale=1000 if st.median(w)<1.5 else 1
                    err=0.5*scale/(x[2]*scale)
                p=x[2]*scale/x[1]
                if not .05<p<20000: continue
                out[r['day']].append((norm(x[0]),share_class(x[0] if not np_ else (x[0]+' '+(x[6] or ''))),p,err,r['fund'],x[0],x[1],x[2]*scale,si,len(sec),x[3:6] if np_ else None))
    pickle.dump(dict(out),open(S+'work/filed.pkl','wb'))
    print(len(out),sum(len(v) for v in out.values()))
    for d in ('2011-03-31','2015-05-31','2020-06-30'):
        rows=out[d]; by=collections.defaultdict(lambda:collections.defaultdict(list))
        for n,c,p,e,f,*_ in rows: by[(n,c)][f].append((e,p))
        multi=0;bad=[]
        for k,v in by.items():
            if len(v)<2: continue
            ps=[min(x) for x in v.values()]; multi+=1
            lo,hi=min(p for _,p in ps),max(p for _,p in ps); tol=2*max(e for e,_ in ps)+0.0006
            if hi/lo-1>tol: bad.append((k,[(f,round(min(x)[1],3)) for f,x in v.items()]))
        print(d,len(rows),len(by),'names in 2+ funds',multi,'disagree',len(bad),bad[:8])
