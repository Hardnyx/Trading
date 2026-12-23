"""jakewright full-history file (to Nov 2024): dividend-adjusted closes; rebuild the price from its own dividends"""
import sys,json; S=__import__('os').environ['HOLDOUT_DIR']+'/'; sys.path.append(S+'pylib')
import pyarrow.parquet as pq, pyarrow.compute as pc, pyarrow as pa, pandas as pd, numpy as np
sec=json.load(open(S+'work/securities.json')); alias={}
W={s for v in sec.values() for s in v['chain']}|{'SPY','WTW','DAY'}
for s in W:
    for a in {s,s.replace('.','-')}: alias.setdefault(a,s)
f=pq.ParquetFile(S+'kg/jake.bin'); keep=pa.array(sorted(alias)); out=[]
for i in range(f.metadata.num_row_groups):
    t=f.read_row_group(i,columns=['Date','Ticker','Close','Dividends','Stock Splits']); t=t.filter(pc.and_(pc.is_in(t['Ticker'],value_set=keep),pc.greater_equal(t['Date'],pa.scalar(pd.Timestamp('2008-01-01').date()))))
    if len(t): out.append(t.to_pandas())
d=pd.concat(out); d['date']=d.Date.astype(str).str[:10]; d['sym']=d.Ticker.map(alias); d=d.dropna(subset=['Close']).sort_values(['sym','date']).drop_duplicates(['sym','date'],keep='last')
res=[]
for s,g in d.groupby('sym',sort=False):
    adj=g.Close.to_numpy(float); dv=np.nan_to_num(g.Dividends.to_numpy(float)); sp=g['Stock Splits'].to_numpy(float); sp=np.where(sp>0,sp,1.0); n=len(adj); c=np.empty(n); fac=1.0
    # provider dividends are in the basis of the last row; the factor walks back from it
    for k in range(n-1,-1,-1):
        c[k]=adj[k]/fac if k==n-1 or dv[k+1]==0 else adj[k]/fac+dv[k+1]
        if k<n-1 and dv[k+1]!=0: fac*=1-dv[k+1]/c[k]; c[k]=adj[k]/fac
    after=np.append(np.cumprod(sp[::-1])[::-1][1:],1.0)
    res.append(pd.DataFrame({'sym':s,'date':g.date.to_numpy(),'close':c,'adj':adj,'div':dv,'split':sp,'raw':c*after}))
r=pd.concat(res); r=r[(r.date<='2022-12-31')&(r.close>0)&(r.adj>0)]; r.to_pickle(S+'work/src-jake.pkl'); g=r.groupby('sym').date.agg(['min','max','size']); print(len(r),g.shape)
want='CMA AES CTLT CTXS OGN TECH CDAY DAY CERN CTRA COG PBCT INFO XLNX WLTW WTW KSU DISCA DISCK WBD MXIM ANSS VIAB VIAC PARA NWSA FOXA UA UAA LIFE SBNY FRC TWTR ATVI ABMD AAPL'.split()
print({w:tuple(g.loc[w]) for w in want if w in g.index})
for w,day in (('AAPL','2012-11-30'),('KO','2012-06-29'),('TGT','2015-03-31'),('CTLT','2021-06-30'),('GE','2018-06-29')): print(w,day,r[(r.sym==w)&(r.date==day)].to_dict('records'))
