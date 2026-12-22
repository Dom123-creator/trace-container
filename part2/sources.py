"""Part A, real logs: for the 18 coding-log memory reads that returned text, which can be traced to the run that wrote them?"""
import json,re,csv,os,datetime
C=os.environ.get('OUT','/tmp/containers'); pat=re.compile(r'[/\\]memory[/\\]|MEMORY\.md|CLAUDE\.md|AGENTS\.md')
R=[r for r in csv.DictReader(open('../results.csv')) if r['set']=='B']; reads=[];writes=[]
for r in R:
    call={}
    for l in open(f"{C}/{int(r['n']):02d}.raw",encoding='utf-8',newline='\n'):
        try:o=json.loads(l)
        except ValueError: continue
        m=o.get('message'); c=m.get('content') if isinstance(m,dict) else None
        for x in c if isinstance(c,list) else []:
            if not isinstance(x,dict): continue
            if x.get('type')=='tool_use' and x['name'] in('Read','Edit','Write','MultiEdit'):
                p=str((x.get('input') or {}).get('file_path') or '')
                if pat.search(p): call[x['id']]=(x['name'],p,x['input'])
            if x.get('type')=='tool_result' and x.get('tool_use_id') in call:
                n,p,i=call[x['tool_use_id']]; t=x['content'] if isinstance(x['content'],str) else ''.join(y.get('text','') for y in x['content'])
                if x.get('is_error') or 'does not exist' in t[:200] or 'tool_use_error' in t: continue
                (reads if n=='Read' else writes).append(dict(trace=r['trace_id'],src=r['source'],time=o['timestamp'],path=p,op=n,text=t,inp=i))
out=[]
for e in reads:
    w=[x for x in writes if x['path']==e['path'] and x['src']==e['src'] and x['time']<e['time']]; last=max(w,key=lambda x:x['time'],default=None)
    out.append(dict(trace=e['trace'],time=e['time'],file=re.split(r'[/\\]',e['path'])[-1],earlier_write_in_logs=bool(w),by_other_run=bool(last and last['trace']!=e['trace'])))
w=csv.DictWriter(open('sources.csv','w',newline=''),out[0].keys()); w.writeheader(); w.writerows(out)
print('reads with text',len(out),'an earlier write is in the logs',sum(o['earlier_write_in_logs'] for o in out),'of those by another run',sum(o['by_other_run'] for o in out))
