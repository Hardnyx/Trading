"""traded (unadjusted) closes and dividends of parents and distributed companies around each event, from the full archives"""
import zipfile,pickle,pandas as pd,sys
S=__import__('os').environ['HOLDOUT_DIR']+'/'
SY=set('''MRO MPC CVC AMCX FO BEAM FBHS ITT XYL XLS EXPE TRIP WMB WPX COP PSX LLL EGL TYC ADT PNR KFT MDLZ KRFT ABT ABBV DF WWAV COV MNK NWSA NWS FOXA FOX MUR MUSA IR ALLE SLM NAVI SPG WPG NOV DNOW TWX TIME CHK SSE NE PGN PGNPQ ADP CDK OXY CRC VNO UE WIN CSAL PPL TLN GCI TGNA BAX BXLT NI CPGX EBAY PYPL DD CC VTR CCP HPQ HPE CSC CSRA HOT ILG IILG WRK NGVT DHR FTV HON ASIX APD VSM JCI ADNT AA ARNC HCP QCP CAG LW XRX CNDT VAR VREX CTXS LOGM DXC CARS JBGS MET BHF MFGP BHI BHGE DLPH APTV DLPH NVT PRSP WYN WH GTX REZI EQT ETRN GE WAB HSIC CVET FMC LTHM DWDP DOW CTVA VFC KTB JEF SPB TT GDI UTX CARR OTIS RTX HWM VNT PFE VTRS AIV AIRC MRK OGN LB BBWI VSCO IBM KD EXC CEG ZBH ZIMV ZIMVV BDX EMBC T WBD LUK CWGL BIIB BIVV MAR VAC DRI FCPT A KEYS DTE DTM SLE HSH DEMB PCS TMUS S SAI SAIC LDOS CCE CCEP FTI THNPY GGP RSE CB ACE LEN LEN.B LEN-B BF.B BF_B BF-B TYC JCI IGT PSA NLOK FII FHI KLAC CNX SNI'''.split())
out={}
z=zipfile.ZipFile(S+'kg/quandl-wiki-prices-us-equites.zip'); n=[x for x in z.namelist() if x.lower().endswith('.csv')][0]; o=[]
for ch in pd.read_csv(z.open(n),chunksize=2_000_000):
    ch=ch[ch.ticker.isin(SY)&(ch.date>='2011-03-01')]; o.append(ch[['ticker','date','close','ex-dividend','split_ratio','adj_close']]) if len(ch) else None
out['wiki']=pd.concat(o); print('wiki',out['wiki'].shape,sorted(SY-set(out['wiki'].ticker)),flush=True)
z=zipfile.ZipFile(S+'kg/us-historical-stock-prices-with-earnings-data.zip'); o=[]; d=[]
with z.open('stocks_latest/stock_prices_latest.csv') as f:
    for ch in pd.read_csv(f,chunksize=3_000_000):
        ch=ch[ch.symbol.isin(SY)&(ch.date>='2011-03-01')]; o.append(ch) if len(ch) else None
out['tsa']=pd.concat(o); print('tsa',out['tsa'].shape,sorted(SY-set(out['tsa'].symbol)),flush=True); print(z.namelist())
pickle.dump(out,open(S+'work/rawc.pkl','wb'))
