"""filer names and CIK by instance ticker and date"""
import glob,gzip,re,collections,pickle
S=__import__('os').environ['HOLDOUT_DIR']+'/'
by=collections.defaultdict(list); forms=collections.defaultdict(list); names={}
for f in sorted(glob.glob(S+'sec/FSDS/sub-*.tsv.gz')):
    L=gzip.open(f,'rt').read().split('\n'); h=L[0].split('\t')
    for l in L[1:]:
        r=dict(zip(h,l.split('\t')))
        if not r.get('cik'): continue
        m=re.match(r'^([a-z][a-z.\-]{0,6}?)[-_]?\d{6,8}',r['instance'].lower())
        t=(m.group(1).strip('-_.').upper() if m else None)
        d=f"{r['filed'][:4]}-{r['filed'][4:6]}-{r['filed'][6:]}"
        if t: by[t].append((d,int(r['cik']),r['name'],r['form']))
        forms[int(r['cik'])].append((d,r['form'],r['period'],r['fy'],r['fp'],r['adsh'],r['name']))
for v in by.values(): v.sort()
pickle.dump({'by':dict(by),'forms':dict(forms)},open(S+'work/fsds.pkl','wb'))
print(len(by),len(forms)); print(by.get('IBM',[])[:2],by.get('BK',[])[:2],by.get('GOOG',[])[:3],by.get('CEPH',[])[:3])
