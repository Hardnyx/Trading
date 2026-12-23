import sys; sys.path.insert(0,__import__('os').environ['HOLDOUT_DIR']+'/work')
import returns as R, statistics as st, collections
O=R.O; n=collections.Counter(); out=[]
for d,nxt,e0,e1 in O.windows(1):
    for t,b in R.B[d].items():
        if not b['tags']: continue
        v,how,k,s=R.outcome(t,d,nxt,e0,e1)
        if how!='complete': continue
        nt=(R.B[nxt].get(t) or {}).get('tags') or []; use=[x for x in b['tags'] if x in nt] or b['tags']; r=[(x,R.level(x,e1)/R.level(x,e0)-1) for x in use if R.live(x,e0,e1)==e1]
        near=sum(abs(q-v)<=.01 for _,q in r)/len(r); n['one source' if len(r)==1 else 'majority within 1 %' if near>=.6 else 'unsettled']+=1
        if len(r)>1 and near<.6: out.append((d,t,round(v,3),[(x,round(float(q),3)) for x,q in r]))
print(n); [print(x) for x in out]
