"""sources accepted in one month only, although the security has filed prices in the months around it: a coincidence of price, not an identity"""
import pickle,collections
S=__import__('os').environ['HOLDOUT_DIR']+'/'
B,SS=pickle.load(open(S+'work/bind.pkl','rb')); D=sorted(B); by=collections.defaultdict(dict)
for i,d in enumerate(D):
    for t,b in B[d].items():
        if b['kind']=='verified': by[b['sid']][i]=(t,set(b['tags']))
n=0; first=[]
for sid,m in by.items():
    for i,(t,tags) in m.items():
        near=[m[j][1] for j in range(i-3,i+4) if j!=i and j in m]
        if len(near)<2: continue
        for x in sorted(tags):
            if not any(x in q for q in near):
                rest=[y for y in tags if any(y in q for q in near)]; n+=1
                print(D[i],t,x,'other sources',sorted(rest)[:4],'FIRST' if B[D[i]][t]['tags'][0]==x else '')
print(n)
