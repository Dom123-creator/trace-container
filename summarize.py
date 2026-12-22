import csv,statistics as st
R=list(csv.DictReader(open('results.csv')))
for r in R:
    for k in 'steps raw zip dedup container container_zip dedup_zip zstd container_zstd literal_lines memory_parts'.split(): r[k]=int(r[k])
for name,S in [('A',[r for r in R if r['set']=='A']),('B',[r for r in R if r['set']=='B']),('ALL',R)]:
    print('\n',name,len(S),'raw MB',round(sum(r['raw'] for r in S)/1e6,2),'median steps',st.median(r['steps'] for r in S))
    for k in 'zip dedup container dedup_zip container_zip zstd container_zstd'.split():
        print(f"  {k:15s} total {sum(r[k] for r in S)/1e6:7.2f} MB  {100*sum(r[k] for r in S)/sum(r['raw'] for r in S):5.1f}% of raw  median {100*st.median(r[k]/r['raw'] for r in S):5.1f}%")
    q=[r['container_zip']/r['zip'] for r in S]; z=[r['container_zstd']/r['zstd'] for r in S]
    print('  cz<zip',sum(x<1 for x in q),'median ratio',round(st.median(q),3),'range',round(min(q),3),round(max(q),3))
    print('  czstd<zstd',sum(x<1 for x in z),'median ratio',round(st.median(z),3),'range',round(min(z),3),round(max(z),3),' cz<zstd raw',sum(r['container_zip']<r['zstd'] for r in S))
    for k in ('exact','edit_caught','erased_part_caught'): print('  ',k,sum(r[k]=='True' for r in S),end='')
    print('\n   literal lines',sum(r['literal_lines'] for r in S),'traces w/ memory parts',sum(r['memory_parts']>0 for r in S), sum(r['memory_parts'] for r in S))
