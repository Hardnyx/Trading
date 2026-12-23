"""sealed outcomes: one total return per member-month, from the close after the cut to the close after the next cut; no signal is read"""
import bisect,pickle,json,csv,gzip,io,hashlib,collections,statistics as st,sys,datetime as dt
sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
import numpy as np, outcomes as O
S=O.S; SR,ENDS,B,SS,CAL,pos=O.SR,O.ENDS,O.B,O.SS,O.CAL,O.pos; DIST=pickle.load(open(S+'work/spins.pkl','rb'))
# single windows settled by the public fact instead of the majority of sources
FACT={('NE','2014-06-30'):('tsa:NE','the other archive misdates the close of 1 August 2014'),('BF.B','2012-11-30'):('wiki:BF.B','4 USD special dividend of December 2012, missing in Yahoo'),('VTR','2015-07-31'):('wiki:VTR','Care Capital Properties distribution of 18 August 2015, missing in Yahoo'),
 ('AA','2016-10-31'):('wiki:ARNC','after 1 November 2016 the member is Arconic, not the new Alcoa Corporation'),('IR','2020-02-29'):('yahoo:TT','the member was Ingersoll-Rand plc, renamed Trane Technologies on 2 March 2020; the symbol passed to another company'),('S','2013-06-30'):('wiki:S','last trade of the old share on 10 July 2013','2013-07-10')}
GAP=5
at=lambda day: bisect.bisect_left(CAL,day)          # some archives print a row on a holiday
def live(tag,e0,e1):
    """last session of the unbroken run that starts at the entry: a silence of more than five sessions ends the series"""
    date=SR[tag][0]; k=int(np.searchsorted(date,e0))
    if k>=len(date) or date[k]!=e0: return None
    while k+1<len(date) and date[k+1]<=e1 and at(date[k+1])-at(date[k])<=GAP: k+=1
    return str(date[k])
def level(tag,day): return O.level(tag,day)
def outcome(t,d,nxt,e0,e1):
    b=B[d][t]; tags=b['tags']; keep=[x for x in tags if x in ((B[nxt].get(t) or {}).get('tags') or [])] if B[nxt].get(t) else []; use=keep or tags
    end={x:live(x,e0,e1) for x in use}; full=[level(x,e1)/level(x,e0)-1 for x in use if end[x]==e1]
    spread=max(full)-min(full) if len(full)>1 else 0.0
    if (t,d) in FACT:
        f=FACT[(t,d)]; return level(f[0],f[2] if len(f)>2 else e1)/level(f[0],e0)-1,'fact',len(full),spread
    if (t,d) in DIST: return DIST[(t,d)],'distribution',len(full),spread
    if full: return st.median(full),'complete',len(full),spread
    limit=lambda x:(dt.date.fromisoformat(ENDS[x.split(':')[0]])-dt.timedelta(12)).isoformat()
    stop=[x for x in use if end[x] and end[x]<limit(x)]
    if stop and not (t in B[nxt] and at(max(end[x] for x in stop))<pos[SS[nxt]]-3):      # still a member a few sessions later: the archive stopped, not the company
        z=max(end[x] for x in stop); r=[level(x,z)/level(x,e0)-1 for x in stop if end[x]==z]; return st.median(r),'terminated',len(r),0.0
    return None,'source-ended' if any(end.values()) else 'no-entry',0,0.0
if __name__=='__main__':
    out=[]; n=collections.Counter(); bad=[]; mk={}
    RATE=json.load(open(S+'work/dgs3mo.json')); spy=dict(zip(SR['yahoo:SPY'][0],SR['yahoo:SPY'][2]))
    for d,nxt,e0,e1 in O.windows(1):
        h=pos[e1]-pos[e0]; r=RATE[max(x for x in RATE if x<=SS[d])]; mk[SS[d]]={'entry':e0,'exit':e1,'sessions':h,'market_return':round(float(spy[e1]/spy[e0]-1),8),'risk_free_return':round(float(np.expm1(np.log1p(r/100)*h/252)),8)}
        for t in sorted(B[d]):
            if not B[d][t]['tags']: n['no daily source']+=1; continue
            v,how,k,s=outcome(t,d,nxt,e0,e1); n[how]+=1; out.append([SS[d],t,'' if v is None else f'{v:.6f}',how,k,f'{s:.4f}'])
            if how in('no-entry','source-ended','terminated') or (how=='complete' and s>.03): bad.append((how,d,t,None if v is None else round(v,3),round(s,3),B[d][t]['tags'][:4],'member next' if t in B[nxt] else ''))
    buf=io.StringIO(); w=csv.writer(buf,lineterminator='\n'); w.writerow(['cut','ticker','total_return','rule','sources','spread']); w.writerows(out); raw=buf.getvalue().encode(); gz=gzip.compress(raw,9,mtime=0); open(S+'outcomes.csv.gz','wb').write(gz); json.dump(mk,open(S+'work/windows.json','w'),indent=0)
    print(len(out),round(len(gz)/1e6,2),'MB',hashlib.sha256(raw).hexdigest()[:16],n); pickle.dump(bad,open(S+'work/bad.pkl','wb'))
    for how in('terminated','source-ended','no-entry'): print(how,[(x[1],x[2],x[3],x[6]) for x in bad if x[0]==how])
    x=[(float(r[2]),r) for r in out if r[2]]; x.sort(key=lambda z:z[0]); print('lowest',[(r[0],r[1],round(v,2),r[3]) for v,r in x[:25]]); print('highest',[(r[0],r[1],round(v,2),r[3]) for v,r in x[-40:]])
