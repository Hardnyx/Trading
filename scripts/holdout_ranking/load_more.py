"""two more free daily sources: joebeachcapital cache (CC0) and hanseopark 2010-2022 (CC0)"""
import zipfile,sys,json
import pandas as pd
sys.argv=['x','none']; S=__import__('os').environ['HOLDOUT_DIR']+'/'
src=open(S+'work/load_daily.py').read().rsplit('J={',1)[0]; exec(src)
def joe():
    z=zipfile.ZipFile(S+'kg/joe.zip'); out=[]
    for n in z.namelist():
        if not n.startswith('sp500_cache/'): continue
        t=n.split('/')[-1][:-4]
        if t not in alias: continue
        d=pd.read_csv(z.open(n))
        if len(d)==0 or 'Adj Close' not in d: continue
        d=d.rename(columns={'Date':'date','Close':'close','Adj Close':'adj','Dividends':'div','Stock Splits':'split'}); d['date']=d.date.astype(str).str[:10]
        d=d[d.date>='2008-01-01'].sort_values('date'); r=d.split.where(d.split>0,1.0); f=r[::-1].cumprod()[::-1].shift(-1).fillna(1.0)
        d['raw']=d.close*f; d['split']=r; d['sym']=alias[t]; out.append(d[['sym','date','close','adj','div','split','raw']])
    fin(pd.concat(out),'joe')
def hans():
    z=zipfile.ZipFile(S+'kg/hanseo.zip'); d=pd.read_csv(z.open('data_origin/FS_sp500_Value.csv'),usecols=['Ticker','Date','Close','Adj Close']); d=d[d.Ticker.isin(alias)]
    d['sym']=d.Ticker.map(alias); d=d.rename(columns={'Date':'date','Close':'close','Adj Close':'adj'}); d['date']=d.date.astype(str).str[:10]; fin(d[['sym','date','close','adj']],'hans')
from concurrent.futures import ThreadPoolExecutor
joe(); hans()
for n in('joe','hans'):
    d=pd.read_pickle(S+f'work/src-{n}.pkl'); g=d.groupby('sym').date.agg(['min','max','size'])
    want='CMA AES CTLT CTXS OGN TECH CDAY CERN CTRA COG PBCT INFO XLNX WLTW WTW KSU DISCA DISCK WBD MXIM ANSS VIAB VIAC NWSA FOXA PCS SUN GR EP MMI CEG MI GENZ Q JCI UA UAA LIFE SBNY FRC'.split()
    print(n,{w:tuple(g.loc[w]) for w in want if w in g.index})
