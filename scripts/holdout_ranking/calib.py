"""size and power of the candidate tests on simulated monthly series of 138 observations (no real data)"""
import sys,time; sys.path.insert(0,__import__('os').environ['TRADING_DIR']+'/scripts')
import numpy as np
from confirmatory_fixed_b_stress import bartlett_statistics as bs, monte_carlo_pvalues as mp
rng=np.random.Generator(np.random.PCG64(20261223)); n=138; N=60000; t0=time.time()
def ar(phi,size,dist='g'):
    e=rng.standard_normal((size,n+50)) if dist=='g' else rng.standard_t(5,(size,n+50))/np.sqrt(5/3)
    x=np.zeros_like(e); x[:,0]=e[:,0]
    for i in range(1,n+50): x[:,i]=phi*x[:,i-1]+e[:,i]
    return x[:,50:]*np.sqrt(1-phi*phi)
for L in (3,15,137):
    ref=np.sort(bs(rng.standard_normal((100000,n)),L)); q=[ref[int(len(ref)*z)] for z in (.95,.975,1-.05/3)]
    row=[]
    for phi in (0,.1,.2,.3): row.append(round(float((mp(bs(ar(phi,N),L),ref)<.05).mean()),3))
    row.append(('t5',round(float((mp(bs(ar(0,N,'t'),L),ref)<.05).mean()),3)))
    pw={}
    for al in (.05,.05/3):
        for m in (2.0,2.5,3.0,3.5,4.0): pw[(round(al,3),m)]=round(float((mp(bs(ar(0,20000)+m/np.sqrt(n),L),ref)<al).mean()),2)
    print('lags',L,'crit',[round(float(z),2) for z in q],'size at 5 % for AR 0,.1,.2,.3,t5',row,'power by effect in standard errors',pw,round(time.time()-t0,1))
