"""Lewellen (2015) Model 2 characteristics from annual reports filed by the cut"""
import math,datetime as dt
ANNUAL={'10-K','10-KT','20-F','40-F'}
SLOPES={'log_size':-.09,'log_bm':.29,'ret_12_2':.93,'log_issues':-.59,'accruals':-1.27,'roa':2.32,'log_ag':-.35}
days=lambda a,b:(dt.date.fromisoformat(b)-dt.date.fromisoformat(a)).days
def annual(facts,tags,s,kind,unit='USD'):
    """{fiscal year end: value}: first tag available, latest vintage filed by s"""
    best={}
    for pr,tag in enumerate(tags):
        for r in (facts.get(tag) or {}).get('units',{}).get(unit,[]):
            if r['filed']>s or r['end']>s or (r.get('form') or '').removesuffix('/A') not in ANNUAL: continue
            if (kind=='flow')!=bool(r.get('start')): continue
            if kind=='flow' and not 340<=days(r['start'],r['end'])<=380: continue
            k=(-pr,r['filed'])
            if r['end'] not in best or k>best[r['end']][0]: best[r['end']]=(k,float(r['val']))
    return {e:v for e,(k,v) in best.items()}
def at(series,end,tol=6):
    """value dated within a few days of `end` (52/53-week years)"""
    c=[(abs(days(e,end)),v) for e,v in series.items() if abs(days(e,end))<=tol]
    return min(c)[1] if c else None
def debt_current(g,s):
    whole=annual(g,['DebtCurrent'],s,'stock'); lt=annual(g,['LongTermDebtCurrent','LongTermDebtAndCapitalLeaseObligationsCurrent','LongTermDebtAndCapitalLeaseObligationsMaturingCurrent','CapitalLeaseObligationsCurrent'],s,'stock')
    st=annual(g,['ShortTermBorrowings','CommercialPaper','NotesPayableCurrent','LoansPayableCurrent','OtherShortTermBorrowings'],s,'stock')
    return whole,lt,st
def characteristics(g,s):
    """accounting part; missing pieces stay None"""
    ni=annual(g,['NetIncomeLoss','ProfitLoss','NetIncomeLossAvailableToCommonStockholdersBasic'],s,'flow'); assets=annual(g,['Assets','LiabilitiesAndStockholdersEquity'],s,'stock')
    out=dict.fromkeys(('log_issues','accruals','roa','log_ag','book')); out['year_end']=None
    if not assets: return out
    ends=[e for e in assets if any(abs(days(e,x))<=6 for x in ni)] or list(assets)
    E=max(ends); 
    if days(E,s)>550: return out
    prev=[e for e in assets if 330<=days(e,E)<=400]; P=max(prev) if prev else None; A=assets[E]; A0=assets[P] if P else None; out['year_end']=E
    if P and A>0 and A0>0:
        out['log_ag']=math.log(A/A0); avg=(A+A0)/2
        ib=at(annual(g,['IncomeLossFromContinuingOperations'],s,'flow'),E); ib=ib if ib is not None else at(ni,E)
        if ib is not None: out['roa']=ib/avg
        ca,cl=annual(g,['AssetsCurrent'],s,'stock'),annual(g,['LiabilitiesCurrent'],s,'stock')
        both=annual(g,['CashCashEquivalentsAndShortTermInvestments'],s,'stock'); cash=annual(g,['CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],s,'stock')
        sti=annual(g,['ShortTermInvestments','MarketableSecuritiesCurrent','AvailableForSaleSecuritiesCurrent','AvailableForSaleSecuritiesDebtSecuritiesCurrent','OtherShortTermInvestments'],s,'stock')
        tax=annual(g,['TaxesPayableCurrent','AccruedIncomeTaxesCurrent'],s,'stock'); whole,lt,st=debt_current(g,s)
        dep=at(annual(g,['DepreciationDepletionAndAmortization','DepreciationAmortizationAndAccretionNet','DepreciationAndAmortization'],s,'flow'),E)
        if dep is None:
            d,a=(at(annual(g,[t],s,'flow'),E) for t in('Depreciation','AmortizationOfIntangibleAssets')); dep=None if d is None else d+(a or 0)
        def nwc(e):
            a,l=at(ca,e),at(cl,e)
            if a is None or l is None: return None
            c=at(both,e)
            if c is None:
                c=at(cash,e)
                if c is None: return None
                c+=at(sti,e) or 0
            b=at(whole,e); b=b if b is not None else (at(lt,e) or 0)+(at(st,e) or 0)
            return (a-c)-(l-b-(at(tax,e) or 0))
        n1,n0=nwc(E),nwc(P)
        # the same cash definition must exist at both ends
        if None not in(n1,n0,dep) and (at(both,E) is None)==(at(both,P) is None): out['accruals']=(n1-n0-dep)/avg
    be=at(annual(g,['CommonStockholdersEquity','StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],s,'stock'),E)
    if be is not None: out['book']=be-(at(annual(g,['PreferredStockValue','PreferredStockValueOutstanding','PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount'],s,'stock'),E) or 0)
    # three years of diluted average shares printed in one report share one split basis
    rows={}
    for pr,tag in enumerate(['WeightedAverageNumberOfDilutedSharesOutstanding','WeightedAverageNumberOfShareOutstandingBasicAndDiluted','WeightedAverageNumberOfSharesOutstandingBasic']):
        for r in (g.get(tag) or {}).get('units',{}).get('shares',[]):
            if r['filed']<=s and r.get('start') and (r.get('form') or '').removesuffix('/A') in ANNUAL and 340<=days(r['start'],r['end'])<=380 and r['val']>0: rows.setdefault((pr,r['accn'],r['filed']),{})[r['end']]=float(r['val'])
    best=None
    for (pr,accn,filed),v in rows.items():
        e=max(v); old=[x for x in v if 690<=days(x,e)<=770]
        if old and abs(days(e,E))<=6 and (best is None or (-pr,filed)>best[0]): best=((-pr,filed),1.5*math.log(v[e]/v[max(old)]))
    if best: out['log_issues']=best[1]
    return out
