"""one tidy frame per free daily source: sym,date,close (split-adjusted or raw),adj (total return)"""
import zipfile,io,json,sys,gzip,glob,os,re
import pandas as pd, numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'
sec=json.load(open(S+'work/securities.json'))
W={s for v in sec.values() for s in v['chain']}|{'SPY'}
alias={}
for s in W:
    for a in {s,s.replace('.','-'),s.replace('.','_'),s.replace('.','')}: alias.setdefault(a,s)
lo,hi='2008-01-01','2022-12-31'
def fin(d,name):
    d=d[(d.date>=lo)&(d.date<=hi)&(d.close>0)&(d.adj>0)].sort_values(['sym','date']).drop_duplicates(['sym','date'],keep='last')
    d.to_pickle(S+f'work/src-{name}.pkl'); g=d.groupby('sym').date.agg(['min','max']); print(name,len(d),len(g),'last',g['max'].max(),flush=True)
def wiki():
    d=pd.read_pickle(S+'work/wiki.pkl'); d['sym']=d.ticker.map(alias)
    d=d.dropna(subset=['sym']).rename(columns={'adj_close':'adj'})
    # raw close kept; split-adjusted price return comes from the split factor
    d['split']=d['split_ratio']; d['div']=d['ex-dividend']; fin(d[['sym','date','close','adj','div','split']],'wiki')
def yahoo():
    out=[]
    for f in glob.glob(S+'yh/*.json.gz'):
        s=os.path.basename(f)[:-8]; b=json.load(gzip.open(f)); k=alias.get(s,s)
        if s.replace('-','.') in W: k=s.replace('-','.')
        q=b['indicators']['quote'][0]; a=b['indicators']['adjclose'][0]['adjclose']; off=b['meta'].get('gmtoffset',-18000)
        date=pd.to_datetime(np.array(b['timestamp'])+off,unit='s').strftime('%Y-%m-%d')
        d=pd.DataFrame({'sym':k,'date':date,'close':q['close'],'adj':a}); 
        dv={pd.Timestamp(int(x['date'])+off,unit='s').strftime('%Y-%m-%d'):x['amount'] for x in (b.get('events',{}).get('dividends') or {}).values()}
        sp={pd.Timestamp(int(x['date'])+off,unit='s').strftime('%Y-%m-%d'):x['numerator']/x['denominator'] for x in (b.get('events',{}).get('splits') or {}).values() if x.get('denominator')}
        d['div']=d.date.map(dv).fillna(0.); d['split']=d.date.map(sp).fillna(1.); out.append(d)
    fin(pd.concat(out),'yahoo')
def zipcsv(name,zf,pat,dayfirst=False):
    z=zipfile.ZipFile(S+'kg/'+zf); out=[]
    seen=set()
    for n in z.namelist():
        m=re.search(pat,n)
        if not m or m.group(1) not in alias or m.group(1) in seen: continue
        try: d=pd.read_csv(z.open(n))
        except Exception as e: print(name,n,type(e).__name__); continue
        d.columns=[c.lower().replace(' ','').replace('adjustedclose','adj').replace('adjclose','adj') for c in d.columns]
        if not {'date','close','adj'}<=set(d.columns): print(n,list(d.columns)); continue
        dd=pd.to_datetime(d['date'],dayfirst=dayfirst,errors='coerce'); d['date']=dd.dt.strftime('%Y-%m-%d'); d['sym']=alias[m.group(1)]; seen.add(m.group(1)); out.append(d[['sym','date','close','adj']])
    fin(pd.concat(out),name)
def tsa():
    z=zipfile.ZipFile(S+'kg/us-historical-stock-prices-with-earnings-data.zip'); out=[]
    with z.open('stocks_latest/stock_prices_latest.csv') as f:
        for ch in pd.read_csv(f,chunksize=3_000_000):
            ch=ch[ch['symbol'].isin(alias)&(ch['date']>=lo)]
            if len(ch): out.append(ch)
    d=pd.concat(out); print(list(d.columns)); d['sym']=d.symbol.map(alias); d=d.rename(columns={'close_adjusted':'adj','split_coefficient':'split'})
    fin(d[['sym','date','close','adj','split']],'tsa')
J={'wiki':wiki,'yahoo':yahoo,'tsa':tsa,'qks':lambda:zipcsv('qks','nasdaq-and-nyse-stocks-histories.zip',r'^full_history/([^/]+)\.csv$|^(?!x)x'),
   'jack':lambda:zipcsv('jack','stock-market-dataset.zip',r'^stocks/([^/]+)\.csv$'),'moon':lambda:zipcsv('moon','stock-market-data.zip',r'/csv/([^/]+)\.csv$',True)}
J[sys.argv[1]]()
