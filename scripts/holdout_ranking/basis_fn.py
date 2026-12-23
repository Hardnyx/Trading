TAGS=('WeightedAverageNumberOfDilutedSharesOutstanding','WeightedAverageNumberOfShareOutstandingBasicAndDiluted','WeightedAverageNumberOfSharesOutstandingBasic')
def shares(g,s):
    """(filed, period end, count) of the latest average diluted share count filed by s"""
    best=None
    for pr,tag in enumerate(TAGS):
        for x in g.get(tag,{}).get('units',{}).get('shares',[]):
            if x['filed']<=s and x['end']<=s and x['val']>0:
                k=(x['end'],x['filed'],-pr)
                if best is None or k>best[0]: best=(k,(x['filed'],x['end'],float(x['val'])))
    return best[1] if best else None
