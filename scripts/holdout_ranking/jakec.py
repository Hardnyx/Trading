"""same from the jakewright file (closes rebuilt before splits) for symbols after 2018 or missing elsewhere"""
import sys; S=__import__('os').environ['HOLDOUT_DIR']+'/'; sys.path.append(S+'pylib')
import pyarrow.parquet as pq, pyarrow.compute as pc, pyarrow as pa, pandas as pd, numpy as np
SY='XYL TRIP AIRC CCP LOGM CNDT QCP VSM LW FTV PYPL HPE DXC ARNC HWM MFGP PRSP BHF OTIS CARR CTVA DOW ETRN VNT LTHM NVT KTB WH OGN KD CEG ZIMV EMBC WBD VSCO VTRS GTX REZI WAB CVET JBGS CC VREX CARS ADNT DTM KEYS FCPT VAC BIVV THNPY TT IR AIV EQT T EXC IBM ZBH BDX BBWI MRK DTE FTV PFE FOXA FOX DIS SPB LEN LEN-B HON DD RTX HSIC FMC VFC GE WYN TNL LUMN'.split()
f=pq.ParquetFile(S+'kg/jake.bin'); keep=pa.array(SY); out=[]
for i in range(f.metadata.num_row_groups):
    t=f.read_row_group(i,columns=['Date','Ticker','Close','Dividends','Stock Splits']); t=t.filter(pc.and_(pc.is_in(t['Ticker'],value_set=keep),pc.greater_equal(t['Date'],pa.scalar(pd.Timestamp('2011-03-01').date()))))
    if len(t): out.append(t.to_pandas())
d=pd.concat(out); d['date']=d.Date.astype(str).str[:10]; d=d.sort_values(['Ticker','date']); d.to_pickle(S+'work/jakec.pkl'); print(d.shape, sorted(set(SY)-set(d.Ticker)))
