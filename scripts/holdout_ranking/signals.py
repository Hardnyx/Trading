"""run the deployed engine on every cut: 4 node processes, one JSON line per cut"""
import sys,json,pickle,subprocess,collections,time,datetime as dt
from multiprocessing import get_context
import numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'
MJS=__import__('os').environ['TRADING_DIR']+'/scripts/holdout_ranking_signals.mjs'
DROP=('series',)
def rows(tag):
    if tag not in ROWS:
        date,rel,adj=SR[tag][:3]; ROWS[tag]=[f'{{"date":"{a}","close":{b:.6g},"adj_close":{c:.8g}}}' for a,b,c in zip(date,rel,adj)]
    return ROWS[tag]
def line(day):
    s=SS[day]; A=pickle.load(open(S+f'asof/{day}.pkl','rb')); W=WT[day]; stocks=[]
    for t in sorted(A):
        a=A[t]
        if a is None or t in SKIP.get(day,()): continue
        tag,lo,k=a['series']; h=rows(tag)[max(lo,k-500):k+1]; b={x:y for x,y in a.items() if x not in DROP and x!='history'}
        stocks.append(json.dumps(b,separators=(',',':'))[:-1]+',"history":['+','.join(h)+']}')
    date=SR['yahoo:SPY'][0]; k=int(np.searchsorted(date,s)); assert date[k]==s
    held=set(A)-set(SKIP.get(day,()))
    spy={'symbol':'SPY','type':'etf','name':'SPDR S&P 500','price':float(SR['yahoo:SPY'][1][k]),'price_date':s,'price_observed_at':s+'T21:00:00+00:00','holdings':{'as_of':day if day<=s else s,'observed_at':s+'T21:00:00+00:00','positions':[{'symbol':t,'weight':w} for t,w in sorted(W.items())]}}
    # the last DGS3MO published by the cut
    r=max(x for x in RATE if x<=s)
    return '{"cut":"'+s+'","rate":'+str(RATE[r])+',"benchmark":'+json.dumps(spy)[:-1]+',"history":['+','.join(rows('yahoo:SPY')[max(0,k-500):k+1])+']},"stocks":['+','.join(stocks)+']}'
def shard(days):
    p=subprocess.Popen(['node',MJS],stdin=subprocess.PIPE,stdout=open(S+f'signals/{days[0]}.jsonl','w'),text=True)
    for d in days: p.stdin.write(line(d)+'\n')
    p.stdin.close(); return days[0],p.wait()
if __name__=='__main__':
    t0=time.time(); SR,_=pickle.load(open(S+'work/series.pkl','rb')); B,SS=pickle.load(open(S+'work/bind.pkl','rb')); WT=pickle.load(open(S+'work/weights.pkl','rb')); RATE=json.load(open(S+'work/dgs3mo.json')); ROWS={}
    try: SKIP=pickle.load(open(S+'work/skip.pkl','rb'))
    except FileNotFoundError: SKIP={}
    import os,glob; os.makedirs(S+'signals',exist_ok=True)
    for f in glob.glob(S+'signals/*.jsonl'): os.remove(f)
    days=sorted(B); days=days if len(sys.argv)<2 else days[::int(sys.argv[1])]; parts=[days[i::4] for i in range(4)]
    with get_context('fork').Pool(4) as p: print(p.map(shard,parts),round(time.time()-t0,1),'s')
