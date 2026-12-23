import json,urllib.request,urllib.parse,time,threading,glob,os
from concurrent.futures import ThreadPoolExecutor
S=__import__('os').environ['HOLDOUT_DIR']+'/'
syms=[os.path.basename(f)[:-8] for f in glob.glob(S+'yh/*.json.gz')]
lock=threading.Lock(); last=[0.0]
def get(s):
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?period1=1672444800&period2={int(time.time())}&interval=1mo&events=split"
    for k in range(4):
        with lock:
            time.sleep(max(0,0.08-(time.monotonic()-last[0]))); last[0]=time.monotonic()
        try:
            b=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read())['chart']['result'][0]
            return s,[[time.strftime('%Y-%m-%d',time.gmtime(x['date'])),x['numerator'],x['denominator']] for x in (b.get('events',{}).get('splits') or {}).values()]
        except Exception as e: time.sleep(1+k)
    return s,None
with ThreadPoolExecutor(8) as ex: r=dict(ex.map(get,syms))
json.dump(r,open(S+'work/later-splits.json','w')); print(len(r),sum(v is None for v in r.values()),{k:v for k,v in r.items() if v})
