"""Holdings rows (name, shares, value) from index-fund reports; price = value/shares."""
import glob,gzip,html,json,os,re,sys,collections,pickle
from concurrent.futures import ProcessPoolExecutor
import xml.etree.ElementTree as ET
S=__import__('os').environ['HOLDOUT_DIR']+'/'
TAG=re.compile(r'<[^>]*>'); NUM=re.compile(r'^\$?\s*\(?([\d,]{1,20})(\.\d+)?\)?$')
FOOT=re.compile(r'\s*(\((?:[a-z]{1,2}|\d{1,2}|[a-z],\s*[a-z]|[a-z]\),\s*\([a-z])\)|[*†‡§@#^+]+|\bL\b$)\s*',re.I)
def clean(t):
    t=html.unescape(TAG.sub(' ',t)).replace('\xa0',' ').replace('\x92',"'").replace('\u2019',"'")
    return ' '.join(t.split())
def cells(chunk):
    out=[]
    for c in re.split(r'<t[dh]\b',chunk,flags=re.I)[1:]:
        c=c.split('>',1)[-1]; c=re.split(r'</t[dh]>',c,flags=re.I)[0]
        c=clean(c)
        if c and c not in('$','%','*','†',')','(','—','-','–'): out.append(c)
    return out
def num(x):
    m=NUM.match(x.replace(' ','')); 
    return int(m.group(1).replace(',','')) + (float(m.group(2)) if m and m.group(2) else 0) if m and re.search(r'\d',m.group(1)) else None
def table_rows(text):
    for chunk in re.split(r'<tr\b',text,flags=re.I)[1:]:
        c=cells(chunk.split('>',1)[-1] if '>' in chunk[:400] else chunk)
        if c: yield c
def holdings(text):
    """sections: consecutive holdings; a subtotal/heading row does not break the section, a page of prose does"""
    sec=[]; gap=0; out=[]
    for c in table_rows(text):
        names=[x for x in c if re.search(r'[A-Za-z]{2}',x) and num(x) is None]
        nums=[(i,num(x)) for i,x in enumerate(c) if num(x) is not None and '%' not in x and '.' not in x]
        ints=[v for _,v in nums if v>0]
        ok=False
        if len(names)>=1 and len(ints)>=2 and len(c)<=9:
            n=max(names,key=len)
            # shares and value: the two integer cells (percent columns carry decimals and are dropped)
            if len(ints)==2: sh,val=ints; ok=len(n)<=90
            elif len(ints)==3 and len(names)==1: sh,val=ints[0],ints[-1]; ok=len(n)<=90
        if ok:
            sec.append((n,sh,val)); gap=0
        else:
            gap+=1
            if gap>25 and sec:
                out.append(sec); sec=[]
    if sec: out.append(sec)
    return out
def nport(raw):
    root=ET.fromstring(raw); loc=lambda n:n.tag.rsplit('}',1)[-1]; rows=[]; info={}
    for n in root.iter():
        if loc(n) in('seriesName','seriesId','repPdDate') and loc(n) not in info: info[loc(n)]=(n.text or '').strip()
        if loc(n)!='invstOrSec': continue
        d={loc(k):(k.text or '').strip() for k in n}
        ids={}
        for k in n.iter():
            if loc(k) in('isin','ticker'): ids[loc(k)]=k.get('value')
        try: b,v=float(d.get('balance') or 0),float(d.get('valUSD') or 0)
        except ValueError: continue
        if d.get('assetCat')=='EC' and b>0 and v>0 and d.get('units')=='NS':
            rows.append((d.get('name'),b,v,d.get('cusip'),ids.get('isin'),ids.get('ticker'),d.get('title')))
    return info,rows
def one(path):
    f=os.path.basename(path); fund,day,form,acc=f[:-3].split('_'); raw=gzip.decompress(open(path,'rb').read())
    if form.startswith('NPORT'):
        info,rows=nport(raw); return {'file':f,'fund':fund,'day':day,'form':form,'nport':info,'sections':[rows]}
    text=raw.decode('utf-8','replace') if b'charset=utf-8' in raw[:4000].lower() else raw.decode('cp1252','replace')
    return {'file':f,'fund':fund,'day':day,'form':form,'sections':[s for s in holdings(text) if len(s)>=15]}
if __name__=='__main__':
    files=sorted(glob.glob(S+'sec/*/*_*.gz')); files=[f for f in files if not f.endswith('.tsv.gz')]
    files=[f for f in files if len(sys.argv)<2 or re.search(sys.argv[1],f)]
    with ProcessPoolExecutor(4) as ex: res=list(ex.map(one,files,chunksize=2))
    pickle.dump(res,open(S+('work/schedules.pkl' if len(sys.argv)<2 else 'work/schedules-part.pkl'),'wb'))
    for r in res[:400] if len(sys.argv)>1 else res[::12]: print(r['file'][:36],[len(s) for s in r['sections']][:14],(r['sections'][0][0] if r['sections'] else None))
