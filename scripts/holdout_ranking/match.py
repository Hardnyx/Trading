"""bind every member-month to a filed price and to daily sources (identity = price level + name)"""
import re,json,pickle,csv,collections,difflib,sys,bisect
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
import pandas as pd, numpy as np
S=__import__('os').environ['HOLDOUT_DIR']+'/'
sys.path.insert(0,S+'work'); from filed_prices import norm,share_class
MANUAL={'GOOGL':['alphabet','google'],'GOOG':['alphabet','google'],'DISCA':['discovery communications','discovery'],'DISCK':['discovery communications','discovery'],
 'FOX':['twenty first century fox','fox'],'FOXA':['twenty first century fox','fox'],'NWS':['news'],'NWSA':['news'],'UA':['under armour'],'UA.C':['under armour'],'CMCSK':['comcast'],
 'BRK.B':['berkshire hathaway'],'BF.B':['brown forman'],'TECH':['bio techne','techne'],'CDAY':['ceridian hcm'],'JCI':['johnson controls','johnson controls international'],'WPO':['washington post'],'SAI':['saic','science applications'],
 'AGN':['allergan'],'ACT':['actavis'],'LSI':['lsi','lsi logic'],'PGN':['progress energy'],'GR':['goodrich'],'SUN':['sunoco'],'MHS':['medco health solutions'],'TIE':['titanium metals'],'CVH':['coventry health care'],
 'PCS':['metropcs communications'],'NYX':['nyse euronext'],'MOLX':['molex'],'BMC':['bmc software'],'HNZ':['h j heinz','hj heinz','heinz h j','heinz hj'],'EP':['el paso'],'MMI':['motorola mobility'],'SLE':['sara lee'],
 'NVLS':['novellus systems'],'CBE':['cooper industries'],'CEG':['constellation energy'],'WFR':['memc electronic materials'],'TLAB':['tellabs'],'CEPH':['cephalon'],'NSM':['national semiconductor'],'LTD':['limited brands','limited'],
 'WLTW':['willis towers watson'],'CTXS':['citrix systems'],'PBCT':["peoples united financial"],'VIAB':['viacom'],'VIAC':['viacomcbs'],'OGN':['organon'],'CTLT':['catalent'],'AES':['aes'],'CMA':['comerica'],'ANSS':['ansys'],'INFO':['ihs markit'],
 'FTR':['frontier communications'],'WIN':['windstream'],'DELL':['dell'],'KSU':['kansas city southern'],'CERN':['cerner'],'XLNX':['xilinx'],'CTRA':['coterra energy'],'COG':['cabot oil gas'],'NWSA':['news'],'IBM':['international business machines','intl business machines'],
 'MEE':['massey energy'],'MI':['marshall ilsley'],'GENZ':['genzyme'],'NOVL':['novell'],'Q':['qwest communications'],'LIFE':['life technologies'],'MHP':['mcgraw hill cos','mcgraw hill'],'CAM':['cameron international'],'PCL':['plum creek timber'],
 'SNDK':['sandisk'],'SPLS':['staples'],'HCBK':['hudson city bancorp'],'RSH':['radioshack'],'WFMI':['whole foods market'],'KFT':['kraft foods'],'FO':['fortune brands'],'MJN':['mead johnson nutrition'],'CFN':['carefusion'],'BMS':['bemis'],'ALXN':['alexion pharmaceuticals'],'MYL':['mylan'],
 'STZ':['constellation brands'],'EL':['estee lauder'],'LUV':['southwest airlines'],'JOYG':['joy global'],'ERTS':['electronic arts'],'AGL':['agl resources'],'GAS':['nicor','agl resources'],'LLY':['eli lilly','lilly eli'],'NTAP':['netapp','network appliance'],'PHM':['pulte','pultegroup','pulte homes'],'FRT':['federal realty','federal realty op'],'DHI':['d r horton','dr horton','horton d r']}
@lru_cache(None)
def sim(a,b):
    if not a or not b: return 0
    A,B=set(a.split()),set(b.split()); j=len(A&B)/min(len(A),len(B))
    return max(difflib.SequenceMatcher(None,a.replace(' ',''),b.replace(' ','')).ratio(), .95*j if a.split()[0]==b.split()[0] else .6*j)
CLS={'GOOGL':'a','GOOG':'c','UA':'a','UA.C':'c','NWSA':'a','NWS':'b','FOXA':'a','FOX':'b','DISCA':'a','DISCK':'c','CMCSA':'a','BF.B':'b','BRK.B':'b'}
def load():
    global M,sec,iv,filed,raw,fs,cal,secid
    M=json.load(open(S+'work/members.json')); sec=json.load(open(S+'work/securities.json')); iv=list(csv.DictReader(open(S+'src/intervals.csv')))
    filed=pickle.load(open(S+'work/filed.pkl','rb')); later=json.load(open(S+'work/later-splits.json')); fs=pickle.load(open(S+'work/fsds.pkl','rb'))['by']
    raw={}
    ends=None
    for k in('yahoo','wiki','tsa','jake','hans','joe','qks','jack','moon'):
        d=pd.read_pickle(S+f'work/src-{k}.pkl')
        if k=='yahoo':
            cal=sorted(d[d.sym=='SPY'].date); ends={max(c for c in cal if c<=x) for x in M}
            f=d.groupby('sym')['split'].transform(lambda s: s[::-1].cumprod()[::-1].shift(-1).fillna(1.0)); lf=d.sym.map(lambda x: float(np.prod([a/b for _,a,b in later.get(x.replace('.','-')) or []])))
            d=d.assign(raw=d.close*f*lf)
        elif k not in('jake','joe'): d=d.assign(raw=d.close)
        d=d[d.date.isin(ends)]; raw[k]=d.set_index(['sym','date'])['raw'].to_dict()
    secid={(day,t):next(f"{t}|{x['start_date']}" for x in iv if x['ticker']==t and x['start_date']<=day and (not x['end_date'] or x['end_date']>day)) for day,ts in M.items() for t in ts}
def names_of(t,v,day):
    out={norm(v['company'] or '')}|set(MANUAL.get(t,[])); y0=str(int(day[:4])-1)+day[4:]; y1=str(int(day[:4])+1)+day[4:]
    for a in v['chain'][:2]:
        for q in {a.replace('.',''),a.replace('.','-')}:
            for r in fs.get(q,[]):
                if y0<=r[0]<=y1: out.add(norm(re.sub(r'/[a-z]{2,3}/?$','',r[2].lower())))
    return {x for x in out if x}
def extra(t,day):
    # successor or renamed listings that carry the same security's history
    if t=='WLTW': return ['WTW']
    if t=='UA' and day<'2016-12-07': return ['UAA']
    if t=='UA.C': return ['UA']
    if t=='NWSA' and day<'2013-06-28': return ['FOXA']
    if t=='NWS' and day<'2013-06-28': return ['FOX']
    if t=='DISCA': return ['WBD']
    if t=='GOOG' and day<'2014-04-03': return ['GOOGL']
    if t=='CDAY': return ['DAY']
    if t=='VIAB': return ['VIA.B']
    return []
# another company that later traded under the member's symbol, or whose price coincided once
NOT={'FTR':('charter',),'ALTR':('opnet',),'ABC':('coresite','core site'),'PEAK':('physicians',),'FISV':('frank',)}
def other(t,n,day): return n.startswith(NOT.get(t,())) or (t=='ACE' and n.startswith('chubb')) or (t=='CB' and day<'2016-01-15' and n.startswith('ace')) or (t=='GAS' and n.startswith('agl') and day<'2011-12-09')
def foreign(t,tag,d):
    """a source symbol that belonged to another company on that date, although its price was within the tolerance"""
    src,sym=tag.split(':')
    return (t=='CB' and d<'2016-01-15' and tag!='wiki:CB') or (t=='ACE' and tag=='wiki:CB') or (t=='WRK' and sym=='SW') or (t=='ABC' and sym=='COR' and src in('tsa','qks','jack')) or (t=='DD' and d<'2017-08-31' and src in('hans','qks','jack','moon'))
def wanted(t,day):
    if t in('GOOG','GOOGL') and day<'2014-04-03': return None
    if t=='UA': return 'a' if day<'2016-12-07' else 'c'
    return CLS.get(t)
def run(day):
    s=max(c for c in cal if c<=day); by=collections.defaultdict(list)
    for n,c,p,e,f,full,sh,val,si,ns,ids in filed.get(day,[]): by[(n,c,full)].append((e,p,f,sh,val,ids))
    tab=[]
    for (n,c,full),v in by.items():
        # one entry per distinct price: a schedule may list two classes, or repeat a table of another date, under one name
        left=sorted(v)
        while left:
            ref=left[0]; same=[x for x in left if abs(x[1]/ref[1]-1)<=1.2*(x[0]+ref[0])+.0004]; left=[x for x in left if x not in same]
            tab.append((ref[1],ref[0],n,c,full,tuple(sorted({x[2] for x in same})),max(x[4] for x in same)))
    tab.sort(key=lambda x:x[0]); keys=[x[0] for x in tab]; out={}
    first=collections.defaultdict(list)
    for x in tab: first[x[2].split()[0] if x[2] else ''].append(x)
    for t in M[day]:
        k=secid[(day,t)]; v=sec[k]; cns=names_of(t,v,day); cand={}; want=wanted(t,day)
        for name in raw:
            for a in v['chain']+[x for x in extra(t,day) if x not in v['chain']]:
                p=raw[name].get((a,s))
                if p and not foreign(t,name+':'+a,day): cand.setdefault(name+':'+a,p)
        best=None
        for tag,p in cand.items():
            for q,e,n,c,full,funds,val in tab[bisect.bisect_left(keys,p*.988):bisect.bisect_right(keys,p*1.012)]:
                gap=abs(q/p-1); sc=max(sim(n,x) for x in cns)
                if (want and c and c!=want) or other(t,n,day): continue
                tight=gap<=1.2*e+.0004
                if not((tight and sc>=.75) or (sc>=.8 and gap<=1.2*e+(.0100 if sc>=.95 and (not want or c==want) else .0065))): continue
                score=(tight,round(sc,2),len(funds),val,-e)
                if best is None or score>best[0]: best=(score,tag,p,q,e,full,n,c,funds)
        if best: out[t]={'status':'verified','sid':k,'src':best[1],'raw':best[2],'filed':best[3],'err':best[4],'name':best[5],'n':best[6],'c':best[7],'funds':best[8],'sim':best[0][1],'tight':best[0][0],'val':best[0][3],'cand':cand}; continue
        # no daily source for this security: the filed row is found by name alone
        opts=[]
        for x in cns:
            for q,e,n,c,full,funds,val in first.get(x.split()[0],[]):
                if (want and c and c!=want) or other(t,n,day): continue
                if re.search(r'\d\.\d+%|due |pfd|preferred|warrant|series|trust [ivx]+|notes?\b|bond',full.lower()): continue
                sc=sim(n,x)
                if sc>=.8: opts.append((round(sc,2),len(funds),val,q,e,full,n,c,funds))
        if opts:
            o=max(opts); out[t]={'status':'name-only','sid':k,'filed':o[3],'err':o[4],'name':o[5],'n':o[6],'c':o[7],'funds':o[8],'sim':o[0],'val':o[2],'cand':cand}
        else: out[t]={'status':'no-match','sid':k,'cand':cand,'names':sorted(cns)}
    return day,s,out
if __name__=='__main__':
    load()
    with ProcessPoolExecutor(4) as ex: R=list(ex.map(run,sorted(M),chunksize=4))
    pickle.dump({d:(s,o) for d,s,o in R},open(S+'work/match.pkl','wb'))
    T=collections.defaultdict(collections.Counter); nm=collections.Counter(); no=collections.Counter()
    for d,s,o in R:
        for t,r in o.items():
            T[d[:4]][r['status']]+=1
            if d not in('2019-05-31','2019-07-31'):
                if r['status']=='name-only': nm[t]+=1
                if r['status']=='no-match': no[t]+=1
    for y in sorted(T): print(y,dict(T[y]))
    print('name-only',sum(nm.values()),len(nm),nm.most_common(90)); print('no-match',len(no),no.most_common(80)); print(collections.Counter(r['src'].split(':')[0] for d,s,o in R for r in o.values() if r['status']=='verified'))
