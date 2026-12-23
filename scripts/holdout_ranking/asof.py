"""as-of engine assets for every member-month, built by the production asset builder on filed facts"""
import sys,json,gzip,glob,pickle,collections,types,bisect,datetime as dt,os,time,math
import numpy as np
from multiprocessing import get_context
S=__import__('os').environ['HOLDOUT_DIR']+'/'; sys.path.insert(0,__import__('os').environ['TRADING_DIR']+'/scripts'); sys.path.insert(1,S+'work')
import refresh_data as R
from universe import SECTOR_PRIORS
FACTS=S+(sys.argv[2] if len(sys.argv)>2 else 'sec/FACTS')+'/facts-*.jsonl.gz'
GICS={"Information Technology":"Tecnología","Financials":"Financiero","Health Care":"Salud","Consumer Discretionary":"Consumo discrecional","Industrials":"Industrial","Energy":"Energía","Utilities":"Servicios públicos","Communication Services":"Comunicación","Real Estate":"Inmobiliario","Materials":"Materiales","Consumer Staples":"Consumo básico",
 # names the list used before today's wording
 "Telecommunications Services":"Comunicación","Telecommunication Services":"Comunicación","Communications Services":"Comunicación","Consumer Services":"Consumo discrecional"}
HIST=5*365+1
CUR={}
class Parsed(dict): pass
def fake_download(url,key,max_age=0,sec=False,payload=None):
    if '/companyfacts/' in url: return CUR['facts']
    if '/submissions/' in url: return CUR['subs']
    raise RuntimeError('not collected: '+url[:80])
def fake_prices(symbol,cutoff):
    if CUR['px'] is None: raise ValueError('no daily source')
    return dict(CUR['px'])
R.download=fake_download; R.prices=fake_prices; R.json=types.SimpleNamespace(loads=lambda x: x if isinstance(x,dict) else json.loads(x),dumps=json.dumps)
# growth evidence is informational only: no forecast reads it
R.annual_eps_history=lambda *a: None
# the production readers depend on the cut only through the rows already filed: same visible rows, same answer
VIS={}; MEMO={}; _ttm,_instant=R.ttm,R.instant
def visible(facts,tags,unit,cut):
    k=(id(facts),tuple(tags),unit); v=VIS.get(k)
    if v is None: v=VIS[k]=sorted({max(r['filed'],r['end']) for tag in tags for r in facts.get(tag,{}).get('units',{}).get(unit,[]) if r.get('end') and r.get('filed')})
    return k+(bisect.bisect_right(v,cut),)
def memo(kind,f):
    def g(facts,tags,cut,unit='USD'):
        k=(kind,)+visible(facts,tags,unit,cut)
        if k not in MEMO: MEMO[k]=f(facts,tags,cut,unit)
        r=MEMO[k]; return dict(r) if isinstance(r,dict) else r
    return g
R.ttm=memo('ttm',_ttm); R.instant=memo('instant',_instant)
def submissions(filings,cut):
    # newest first, as the provider lists them
    rows=[f for f in sorted(filings,key=lambda f:(f[1],f[3]),reverse=True) if f[1]<=cut]
    rows=[f for f in rows if f[0] in('10-K','10-Q','20-F','10-K/A','10-Q/A')][:10]
    return Parsed(filings={'recent':{'form':[f[0] for f in rows],'filingDate':[f[1] for f in rows],'reportDate':[f[2] for f in rows],'accessionNumber':[f[3] for f in rows],'primaryDocument':['']*len(rows)}})
def price_block(tags,s,price):
    """production price fields at session s in the share basis of the cut, from the first bound source that has the session"""
    for tag in tags:
        date,rel,adj,div,splits=SR[tag]; k=int(np.searchsorted(date,s))
        if k>=len(date) or date[k]!=s: continue
        lo=int(np.searchsorted(date,(dt.date.fromisoformat(s)-dt.timedelta(HIST)).isoformat())); scale=price/rel[k]
        if k+1-lo<63: return None,None
        year=(dt.date.fromisoformat(s)-dt.timedelta(365)).isoformat(); j=int(np.searchsorted(date,year,side='right'))
        if splits is None:
            splits=next((SR[x][4] for x in tags if SR[x][4] is not None),None)
            if splits is None: splits=next((SR[f'{k2}:{tag.split(":")[1]}'][4] for k2 in('yahoo','wiki','tsa','jake','joe') if SR.get(f'{k2}:{tag.split(":")[1]}',(0,)*5)[4]),[])
        first,prior=str(date[lo]),k-1; own=[(a,b) for a,b in splits if first<=a<=s]
        # the builder needs only the first and the last two rows; the engine gets the series by reference
        hist=[{'date':first,'close':float(rel[lo]*scale)},{'date':str(date[prior]),'close':float(rel[prior]*scale)},{'date':s,'close':float(price)}]
        return {'splits':[{'date':a,'ratio':b} for a,b in own],'history':hist,'price':float(price),'price_date':s,'price_observed_at':s+'T21:00:00+00:00','price_source':tag,
            'change':hist[-1]['close']/hist[-2]['close']-1,'dividend_per_share':round(float((div[j:k+1]*scale).sum()),6),'currency':'USD','source_url':tag},(tag,lo,k)
    return None,None
def eps_periods(rec):
    g=(rec.get('facts') or {}).get('us-gaap',{}); out=[]
    for tag in('EarningsPerShareDiluted','EarningsPerShareBasic','EarningsPerShareBasicAndDiluted'):
        for r in g.get(tag,{}).get('units',{}).get('USD/shares',[]): out.append((r['filed'],r['end']))
    return sorted(set(out))
def load():
    global SR,B,SS,F,SEC,DAYS
    SR,_=pickle.load(open(S+'work/series.pkl','rb')); B,SS=pickle.load(open(S+'work/bind.pkl','rb')); DAYS=sorted(B)
    F={}
    for f in sorted(glob.glob(FACTS)):
        for line in gzip.open(f,'rt'):
            r=json.loads(line); F[r['cik']]=r
def one(job):
    """all cuts of one registrant"""
    cik,items=job; rec=F.get(cik) or {}; facts=Parsed(entityName=rec.get('entity'),facts=rec.get('facts') or {}); out=[]
    CUR['facts']=facts; VIS.clear(); MEMO.clear()
    for day,t,sector in items:
        s=SS[day]; b=B[day][t]; CUR['subs']=submissions(rec.get('filings') or [],s); px,ref=price_block(b['tags'],s,b['price']) if b['tags'] else (None,None); CUR['px']=px
        growth,multiple=SECTOR_PRIORS[sector]
        asset,errors=R.build_asset((t,b['name'] or t,sector,cik or -1,growth,multiple),s,{})
        if asset is None: out.append((day,t,None,errors)); continue
        asset['history']=[]; asset['series']=ref
        for k in('distribution_index','earnings_history'): asset.pop(k,None)
        asset['financials'].pop('earnings_history',None); asset['financials'].pop('growth_research',None)
        out.append((day,t,asset,errors))
    return out
