"""holder's return over the windows that contain a distribution: (shares kept x close + shares received x close + cash) / close paid - 1, all from traded closes"""
import pickle,sys,statistics as st
sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
sys.path.append(__import__('os').environ['HOLDOUT_DIR']+'/pylib')
import numpy as np, pandas as pd, outcomes as O
S=O.S; R=pickle.load(open(S+'work/rawc.pkl','rb')); J=pd.read_pickle(S+'work/jakec.pkl')
W={(t,d):(c,x) for t,d,c,x in zip(R['wiki'].ticker,R['wiki'].date,R['wiki'].close,R['wiki']['ex-dividend'])}
T={(t,str(d)[:10]):c for t,d,c in zip(R['tsa'].symbol,R['tsa'].date,R['tsa'].close)}
K={}
for s,g in J.groupby('Ticker',sort=False):
    adj=g.Close.to_numpy(float); dv=np.nan_to_num(g.Dividends.to_numpy(float)); sp=g['Stock Splits'].to_numpy(float); sp=np.where(sp>0,sp,1.0); n=len(adj); c=np.empty(n); fac=1.0
    for k in range(n-1,-1,-1):
        c[k]=adj[k]/fac if k==n-1 or dv[k+1]==0 else adj[k]/fac+dv[k+1]
        if k<n-1 and dv[k+1]!=0: fac*=1-dv[k+1]/c[k]; c[k]=adj[k]/fac
    aft=np.append(np.cumprod(sp[::-1])[::-1][1:],1.0)
    for d,v in zip(g.date,c*aft): K[(s,d)]=float(v)
LATER=__import__('json').load(open(S+'work/later-splits.json'))
def yraw(sym,day):
    """traded close from Yahoo: its split-consistent close times every later split factor (distributions included)"""
    q=O.SR.get('yahoo:'+sym)
    if not q: return None
    k=int(np.searchsorted(q[0],day))
    if k>=len(q[0]) or q[0][k]!=day: return None
    return float(q[1][k])*float(np.prod([b for a,b in q[4] if a>day]))*float(np.prod([a/b for _,a,b in LATER.get(sym.replace('.','-')) or []]))
# month-end price printed in fund reports when no archive has the distributed company
FILED={('SSE','2014-07-01'):23.55,('PGN','2014-09-02'):9.32,('CSAL','2015-05-01'):30.08,('TLN','2015-07-01'):17.16,('CWGL','2013-03-01'):8.04,('AIRC','2021-01-04'):38.41}
SKIP={('wiki','NE','2014-08-01')}
def px(sym,day):
    """traded close: the archives that keep unadjusted closes first"""
    a=[(n,v) for n,v in (('wiki',(W.get((sym,day)) or (None,))[0]),('tsa',T.get((sym,day))),('yahoo',yraw(sym,day)),('jake',K.get((sym,day))),('filed',FILED.get((sym,day)))) if v and v==v and (n,sym,day) not in SKIP]
    return a
# (member, cut, symbol of the parent at exit, parent shares kept per share, [(child, shares per share)], cash per share)
E=[('MRO','2011-05-31','MRO',1,[('MPC',.5)],0),('CVC','2011-05-31','CVC',1,[('AMCX',.25)],.15),('FO','2011-09-30','BEAM',1,[('FBHS',1)],0),('ITT','2011-09-30','ITT',.5,[('XYL',1),('XLS',1)],0),('MAR','2011-10-31','MAR',1,[('VAC',.1)],.10),
('EXPE','2011-11-30','EXPE',.5,[('TRIP',.5)],0.07),('WMB','2011-11-30','WMB',1,[('WPX',1/3)],.25),('COP','2012-03-31','COP',1,[('PSX',.5)],0),('SLE','2012-05-31','HSH',.2,[('DEMB',1)],3.0),('LLL','2012-06-30','LLL',1,[('EGL',1/6)],0),('TYC','2012-08-31','TYC',1,[('ADT',.5),('PNR',.239943)],0),
('KFT','2012-09-30','MDLZ',1,[('KRFT',1/3)],0),('ABT','2012-11-30','ABT',1,[('ABBV',1)],0),('LUK','2013-01-31','LUK',1,[('CWGL',.1)],0),('DF','2013-04-30','DF',1,[('WWAV',.25544448+.36498536*16.54/17.44)],0),('COV','2013-05-31','COV',1,[('MNK',.125)],0),('NWSA','2013-05-31','FOXA',1,[('NWSA',.25)],0),
('MUR','2013-07-31','MUR',1,[('MUSA',.25)],.3125),('SAI','2013-08-31','LDOS',.25,[('SAIC',1/7)],0),('IR','2013-10-31','IR',1,[('ALLE',1/3)],0),('SLM','2014-03-31','SLM',1,[('NAVI',1)],0),('SPG','2014-04-30','SPG',1,[('WPG',.5)],1.30),('NOV','2014-04-30','NOV',1,[('DNOW',.25)],0),('TWX','2014-05-31','TWX',1,[('TIME',.125)],0),
('CHK','2014-05-31','CHK',1,[('SSE',1/14)],0),('NE','2014-07-31','NE',1,[('PGN',1/3)],.375),('ADP','2014-08-31','ADP',1,[('CDK',1/3)],.48),('A','2014-09-30','A',1,[('KEYS',.5)],0),('OXY','2014-10-31','OXY',1,[('CRC',.4)],0),('VNO','2014-12-31','VNO',1,[('UE',.5)],0),('WIN','2015-03-31','WIN',1/6,[('CSAL',.2)],.25),
('PPL','2015-05-31','PPL',1,[('TLN',.1249)],.3725),('GCI','2015-05-31','TGNA',1,[('GCI',.5)],0),('BAX','2015-05-31','BAX',1,[('BXLT',1)],.52),('DD','2015-05-31','DD',1,[('CC',.2)],0),('NI','2015-06-30','NI',1,[('CPGX',1)],.155),('EBAY','2015-06-30','EBAY',1,[('PYPL',1)],0),('HPQ','2015-09-30','HPQ',1,[('HPE',1)],0),
('CSC','2015-10-31','CSC',1,[('CSRA',1)],10.50),('DRI','2015-10-31','DRI',1,[('FCPT',1/3)],0),('CCE','2016-04-30','CCEP',1,[],14.5),('HOT','2016-04-30','HOT',1,[('ILG',.5)],.375),('WRK','2016-04-30','WRK',1,[('NGVT',1/6)],.375),('DHR','2016-06-30','DHR',1,[('FTV',.5)],0),('TYC','2016-08-31','JCI',.955,[],0),('HON','2016-08-31','HON',1,[('ASIX',.04)],0),('APD','2016-08-31','APD',1,[('VSM',.5)],.86),
('AA','2016-09-30','ARNC',1/3,[('AA',1/9)],.03),('HCP','2016-09-30','HCP',1,[('QCP',.2)],.0),('JCI','2016-09-30','JCI',1,[('ADNT',.1)],0),('CAG','2016-10-31','CAG',1,[('LW',1/3)],.0),('XRX','2016-11-30','XRX',1,[('CNDT',.2)],.0775),('VAR','2016-12-31','VAR',1,[('VREX',.4)],0),('CTXS','2016-12-31','CTXS',1,[('LOGM',.1718)],0),('BIIB','2017-01-31','BIIB',1,[('BIVV',.5)],0),
('HPE','2017-02-28','HPE',1,[('DXC',.085904)],.065),('TGNA','2017-04-30','TGNA',1,[('CARS',1/3)],0),('BHI','2017-06-30','BHGE',1,[],17.5),('VNO','2017-06-30','VNO',1,[('JBGS',.5)],0),('HPE','2017-07-31','HPE',1,[('MFGP',.13732611)],0),('MET','2017-07-31','MET',1,[('BHF',1/11)],.40),('DLPH','2017-11-30','APTV',1,[('DLPH',1/3)],0),
('PNR','2018-03-31','PNR',1,[('NVT',1)],.35),('DXC','2018-04-30','DXC',1,[('PRSP',.5)],0),('WYN','2018-04-30','TNL',1,[('WH',1)],0),('HON','2018-08-31','HON',1,[('GTX',.1)],0),('HON','2018-09-30','HON',1,[('REZI',1/6)],0),('EQT','2018-10-31','EQT',1,[('ETRN',.8)],.03),('GE','2019-01-31','GE',1,[('WAB',.005371)],.01),('HSIC','2019-01-31','HSIC',1,[('CVET',.4)],0),
('FOXA','2019-02-28','FOXA',1/3,[],38.0),('FOX','2019-02-28','FOX',1/3,[],38.0),('FMC','2019-02-28','FMC',1,[('LTHM',.935301)],.40),('DWDP','2019-03-31','DWDP',1,[('DOW',1/3)],0),('VFC','2019-04-30','VFC',1,[('KTB',1/7)],0),('DWDP','2019-04-30','DD',1/3,[('CTVA',1/3)],.10),('JEF','2019-08-31','JEF',1,[('SPB',.024885)],0),
('IR','2020-01-31','TT',1,[('GDI',.8824)],0),('ARNC','2020-02-29','HWM',1,[('ARNC',.25)],0),('UTX','2020-03-31','RTX',1,[('CARR',1),('OTIS',.5)],0),('FTV','2020-09-30','FTV',1,[('VNT',.4)],0),('PFE','2020-10-31','PFE',1,[('VTRS',.124079)],.38),('AIV','2020-10-31','AIV',1,[],.82),('AIV','2020-11-30','AIV',1,[('AIRC',1)],0),('FTI','2021-01-31','FTI',1,[('THNPY',.2)],0),
('MRK','2021-05-31','MRK',1,[('OGN',.1)],.65),('DTE','2021-05-31','DTE',1,[('DTM',.5)],1.085),('LB','2021-07-31','BBWI',1,[('VSCO',1/3)],.15),('IBM','2021-10-31','IBM',1,[('KD',.2)],1.64),('EXC','2022-01-31','EXC',1,[('CEG',1/3)],.3375),('ZBH','2022-01-31','ZBH',1,[('ZIMV',.1)],0),('BDX','2022-02-28','BDX',1,[('EMBC',.2)],.87),('T','2022-03-31','T',1,[('WBD',.241917)],.2775)]
if __name__=='__main__':
    win={d:(e0,e1) for d,n,e0,e1 in O.windows(1)}; res={}
    for t,d,par,keep,ch,cash in E:
        e0,e1=win[d]; b=O.B[d].get(t)
        if not b: print(t,d,'not a member'); continue
        v=O.outcome(b['tags'],e0,e1)[1]; old=px(t,e0) or px({'KFT':'MDLZ','FO':'BEAM','UTX':'RTX','DWDP':'DD','LB':'BBWI','AA':'ARNC','NWSA':'FOXA'}.get(t,t),e0); p1=px(par,e1); cs=[(c,k,px(c,e1)) for c,k in ch]
        if not old or not p1 or any(not x[2] for x in cs): print(t,d,'MISSING',old,p1,cs,[(a,round(x,3)) for a,x in v]); continue
        r=(keep*p1[0][1]+sum(k*x[0][1] for _,k,x in cs)+cash)/old[0][1]-1; res[(t,d)]=r; m=st.median([x for _,x in v]) if v else float('nan')
        print(f'{t:5}{d} {e0} {e1} formula {r:+.3f} median {m:+.3f} {"<<<" if abs(r-m)>.01 else ""}',[(a.split(":")[0],round(float(x),3)) for a,x in v],'| in',[(a,round(x,2)) for a,x in old],'out',[(a,round(x,2)) for a,x in p1],[(c,[(a,round(y,2)) for a,y in x]) for c,k,x in cs])
    pickle.dump(res,open(S+'work/spins.pkl','wb'))
