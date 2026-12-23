"""final registrant of every member-month"""
import sys; sys.argv=['x','x','sec/FACTS2']; sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
import asof,pickle,collections,bisect,re,datetime as dt,json,gzip,glob
S=asof.S
from match import sim
from filed_prices import norm
B,SS=pickle.load(open(S+'work/bind.pkl','rb')); DAYS=sorted(B); F={}
for f in sorted(glob.glob(S+'sec/FACTS2/facts-*.gz')):
    for line in gzip.open(f,'rt'):
        r=json.loads(line); F[r['cik']]=(asof.eps_periods(r),r.get('entity') or r.get('name') or '',[x[1] for x in sorted(r.get('filings') or [],key=lambda x:x[1])])
W=pickle.load(open(S+'work/wiki-lists.pkl','rb')); K=pickle.load(open(S+'work/cik.pkl','rb')); fin=pickle.load(open(S+'work/cik-final.pkl','rb')); forms=pickle.load(open(S+'work/fsds.pkl','rb'))['forms']
src=open(S+'work/cik_final.py').read(); exec(next(l for l in src.splitlines() if l.startswith('BAD=')))
last={c:sorted(r[0] for r in rows) for c,rows in forms.items()}
latest=lambda c,day: (lambda L,i: L[i-1] if i else '')(last.get(c,[]),bisect.bisect_right(last.get(c,[]),day)); back=lambda day,n:(dt.date.fromisoformat(day)-dt.timedelta(n)).isoformat()
def last_eps(c,s):
    v=F[c][0] if c in F else []; i=bisect.bisect_right(v,(s,'9')); return max((e for _,e in v[max(0,i-60):i]),default='')
nm=lambda x: norm(re.sub(r'/[a-z]{2,3}/?$','',x.lower()))
def names(c,day): return {nm(r[6]) for r in forms.get(c,[]) if back(day,500)<=r[0]<=back(day,-200)} or {nm(F[c][1])} if c in F else {nm(r[6]) for r in forms.get(c,[])}
FIX={'VFC':103379,'BCR':9892,'MCK':927653,'JKHY':779152,'AOS':91142,'OI':812074,'AIG':5272,'HBI':1359841,'URI':1067701,'NAVI':1593538,'GGP':1496048,'VIAC':813828,'PEAK':765880,'GCI':39899,'EVHC':1678531}
# (ticker, first day, last day, registrant): the name changed hands on a known date
DATED=[('AGN','','2015-03-17',850693),('AGN','2015-03-18','9',1578845),('CB','','2016-01-14',20171),('CB','2016-01-15','9',896159),('NWSA','','2013-06-28',1308161),('NWSA','2013-06-29','9',1564708),('NWS','','2013-06-28',1308161),('NWS','2013-06-29','9',1564708),('IR','','2020-02-29',1466258),('IR','2020-03-01','9',1699150),('TT','','9',1466258),('JCI','','2016-09-01',53669),('JCI','2016-09-02','9',833444),('WRK','','2018-11-01',1636023),('WRK','2018-11-02','9',1732845)]
later={}
for (d,t),c in sorted(fin.items()): later[B[d][t]['sid']]=c
cik={}; diff=collections.defaultdict(list); none=collections.Counter()
for d in DAYS:
    s=SS[d]
    for t,b in B[d].items():
        w=W[d].get(t); wc=w[1] if w else None
        if t in FIX: cik[(d,t)]=FIX[t]; continue
        k=next((c for x,a,z,c in DATED if x==t and a<=d<=z),None)
        if k: cik[(d,t)]=k; continue
        idx=[(latest(k,d)>=back(d,200),round(sc,1),latest(k,d),k) for k,sc in K['cands'][b['sid']].items() if (t,k) not in BAD and latest(k,d)>=back(d,460)]
        c=[x for x in dict.fromkeys((max(idx)[3] if idx else None,wc,fin.get((d,t)))) if x]
        if not c: cik[(d,t)]=later.get(b['sid']); none[t]+=1; continue
        key=lambda k:(last_eps(k,s),latest(k,d),round(max((sim(nm(b['name'] or ''),x) for x in names(k,d)),default=0),1),k==wc)
        best=max(c,key=key); cik[(d,t)]=best
        if len(c)>1: diff[(t,best,*[x for x in c if x!=best])].append((d,last_eps(best,s),last_eps([x for x in c if x!=best][0],s)))
pickle.dump(cik,open(S+'work/cik-v2.pkl','wb'))
en=lambda c: (F[c][1] if c in F else '?')[:26]
for k,v in sorted(diff.items(),key=lambda x:-len(x[1])): print(k[0],len(v),v[0][0],v[-1][0],'|',k[1],en(k[1]),v[-1][1],'|',k[2],en(k[2]),v[-1][2])
print('none',none)
# registrants without per-share results for long
no=collections.Counter(); tot=collections.Counter()
for (d,t),c in cik.items():
    tot[t]+=1
    if last_eps(c,SS[d])<back(SS[d],200) if c in F else True: no[(t,c)]+=1
print('stale or no EPS',sum(no.values()),[(t,c,en(c),n) for (t,c),n in no.most_common(70)])
