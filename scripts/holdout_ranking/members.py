import csv,json,calendar
S=__import__('os').environ['HOLDOUT_DIR']+'/'
comp=[(r['date'],r['tickers'].split(',')) for r in csv.DictReader(open(S+'src/comp.csv'))]
iv=list(csv.DictReader(open(S+'src/intervals.csv')))
def mem(day):
    last=None
    for d,t in comp:
        if d<=day: last=t
        else: break
    return last
def months(a='2011-02',b='2022-10'):
    y,m=map(int,a.split('-'))
    while f'{y}-{m:02d}'<=b:
        yield f'{y}-{m:02d}-{calendar.monthrange(y,m)[1]:02d}'
        y,m=(y+1,1) if m==12 else (y,m+1)
if __name__=='__main__':
    M={d:sorted(mem(d)) for d in months('2011-03','2022-09')}
    json.dump(M,open(S+'work/members.json','w'))
    print(len(M),len(set().union(*M.values())))
