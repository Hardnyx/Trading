"""ticker-at-date -> last ticker of the same security, following rename links."""
import csv,json,collections
S=__import__('os').environ['HOLDOUT_DIR']+'/'
rows=list(csv.DictReader(open(S+'src/changes.csv')))
nxt=collections.defaultdict(list)
for r in rows:
    if r['action']=='remove' and r['reason'] in('rename','domicile') and r['related']: nxt[r['ticker']].append((r['date'],r['related']))
iv=list(csv.DictReader(open(S+'src/intervals.csv')))
def final(t,day):
    """follow renames after `day`"""
    seen=[t]; d=day
    while True:
        c=sorted(x for x in nxt.get(t,[]) if x[0]>d)
        if not c: return t,seen
        # the rename must close the interval that contains d
        end=[i['end_date'] for i in iv if i['ticker']==t and i['start_date']<=d and (not i['end_date'] or i['end_date']>d)]
        if not end or not end[0] or c[0][0]!=end[0]: 
            return t,seen
        d,t=c[0]; seen.append(t)
if __name__=='__main__':
    M=json.load(open(S+'work/members.json')); out={}
    for day,ts in M.items():
        for t in ts:
            iv_=[i for i in iv if i['ticker']==t and i['start_date']<=day and (not i['end_date'] or i['end_date']>day)]
            key=f"{t}|{iv_[0]['start_date']}" if iv_ else f"{t}|?"
            if key not in out:
                f,seen=final(t,day); last=[i for i in iv if i['ticker']==f and i['start_date']>=(iv_[0]['start_date'] if iv_ else '')]
                out[key]={'ticker':t,'company':iv_[0]['company'] if iv_ else None,'start':iv_[0]['start_date'] if iv_ else None,'end':iv_[0]['end_date'] if iv_ else None,'final':f,'chain':seen}
    json.dump(out,open(S+'work/securities.json','w'),indent=0)
    print(len(out), sum(1 for v in out.values() if len(v['chain'])>1), [k for k in out if k.endswith('?')])
    print([ (v['chain'],v['company']) for v in out.values() if len(v['chain'])>1][:60])
