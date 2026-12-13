"""Cache citation inputs before building. A stopped collection can be resumed."""
from collect import focal, groups, parallel, neighborhoods, annual_union
from collections import Counter

if __name__=='__main__':
    papers=focal()
    print('Frame sizes',Counter(w['frame'] for w in papers))
    print('Team sizes',Counter(min(10,len(w['authorships'])) for w in papers))
    print('Estimated pages',sum(-(-sum(w['cited_by_count'] for w in batch)//200) for batch in groups(papers)))
    print('Cohort locked',len(papers),flush=True)
    out=parallel(neighborhoods,list(groups(papers)))
    print('Direct citing records',sum(map(len,out)),flush=True)
    unions=parallel(annual_union,papers)
    print('Annual unions',len(unions),sum(sum(u.values()) for u in unions),flush=True)
