"""sealed panel: one row per issuer and cut, inputs and forecasts only"""
import pickle,json,glob,csv,gzip,io,hashlib,collections,math,sys
import numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'; sys.path.insert(0,S+'work')
from composite import SLOPES
B,SS=pickle.load(open(S+'work/bind.pkl','rb')); W=pickle.load(open(S+'work/weights.pkl','rb')); ids,sector=pickle.load(open(S+'work/ids.pkl','rb')); X=pickle.load(open(S+'work/chars.pkl','rb')); inv={v:k for k,v in SS.items()}
KEY={'log_size':'log_size','log_bm':'log_bm','ret_12_2':'mom','log_issues':'log_issues','accruals':'accruals','roa':'roa','log_ag':'log_ag'}
SIG={}; MK={}
for f in glob.glob(S+'signals/*.jsonl'):
    for l in open(f): r=json.loads(l); d=inv[r['cut']]; SIG[d]={x['symbol']:x for x in r['rows']}; MK[d]=(r['risk_free'],r['market_return'],r['covered_weight'])
def composite(rows):
    """winsorised at 1/99 %, missing at the cross-sectional mean (Lewellen 2015, table 3 slopes of model 2, large stocks)"""
    F=np.zeros(len(rows))
    for k,b in SLOPES.items():
        v=np.array([np.nan if r[KEY[k]] is None else r[KEY[k]] for r in rows],float); ok=np.isfinite(v); lo,hi=np.percentile(v[ok],[1,99]); w=np.clip(v,lo,hi); w[~ok]=w[ok].mean(); F+=b*(w-w.mean())
    return F
COL=['cut','ticker','cik','sector','index_weight','price','price_source','binding','status','anchor','alpha','beta','omega','raw_signal','earnings_yield','composite',*SLOPES]
# six significant digits for prices and signals, four for characteristics and weights
DIG={c:6 for c in('price','anchor','alpha','beta','omega','raw_signal','earnings_yield','composite')}
f6=lambda v,c='': '' if v is None or (isinstance(v,float) and not math.isfinite(v)) else f'{v:.{DIG.get(c,4)}g}' if isinstance(v,float) else str(v)
out=[]; drop=collections.Counter()
for d in sorted(B):
    if d not in SIG: continue
    best={}
    for t,b in B[d].items():
        if not b['tags'] or t not in SIG[d]: drop['no daily source']+=1; continue
        c=ids[(d,t)]; w=W[d].get(t) or 0
        if c in best: drop['second share class']+=1
        if c not in best or (w,t)>best[c][:2]: best[c]=(w,t)
    ts=sorted(t for _,t in best.values()); rows=[{**dict.fromkeys(KEY.values()),**X[d][t]} for t in ts]; F=composite(rows)
    for t,x,c in zip(ts,rows,F):
        s=SIG[d][t]; b=B[d][t]
        out.append([SS[d],t,ids[(d,t)],sector[(d,t)],W[d].get(t),b['price'],b['tags'][0],b['kind'],s['status'],s.get('anchor'),s.get('alpha'),s.get('beta'),s.get('omega'),s.get('raw_signal'),s.get('earnings_yield'),float(c),*[x[KEY[k]] for k in SLOPES]])
buf=io.StringIO(); w=csv.writer(buf,lineterminator='\n'); w.writerow(COL)
for r in out: w.writerow([f6(v,c) for c,v in zip(COL,r)])
raw=buf.getvalue().encode(); gz=gzip.compress(raw,9,mtime=0); open(S+'panel.csv.gz','wb').write(gz)
json.dump({SS[d]:MK[d] for d in sorted(MK)},open(S+'work/market-inputs.json','w'))
print(len(out),'rows',len(gz)/1e6,'MB',hashlib.sha256(raw).hexdigest()[:16],drop,collections.Counter(r[8] for r in out))
