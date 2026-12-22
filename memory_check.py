"""For each Read of a memory file in Set B: did it return text, is that text in the
container, and does the logs' own record show the same file changed later?"""
import json,re,csv,glob
from container import *
pat=re.compile(r'[/\\]memory[/\\]|MEMORY\.md|CLAUDE\.md|AGENTS\.md')
R=[r for r in csv.DictReader(open('results.csv')) if r['set']=='B']
reads=[];writes=[]
for r in R:
    base=f"/tmp/containers/{int(r['n']):02d}"
    parts=json.loads(unzipped(open(base+'.zip','rb').read())['parts.json'].decode('utf-8','surrogatepass'))
    mem={v for k,v in parts if k=='memory_read' and isinstance(v,str)}
    call={}
    for i,l in enumerate(open(base+'.raw',encoding='utf-8',newline='\n')):
        try:o=json.loads(l)
        except ValueError: continue
        m=o.get('message'); c=m.get('content') if isinstance(m,dict) else None
        for x in c if isinstance(c,list) else []:
            if not isinstance(x,dict): continue
            if x.get('type')=='tool_use' and x['name'] in('Read','Edit','Write','MultiEdit'):
                p=str((x.get('input') or {}).get('file_path') or '')
                if pat.search(p): call[x['id']]=(x['name'],p)
            if x.get('type')=='tool_result' and x.get('tool_use_id') in call:
                n,p=call[x['tool_use_id']]; t=x['content'] if isinstance(x['content'],str) else ''.join(y.get('text','') for y in x['content'])
                bad=bool(x.get('is_error')) or 'does not exist' in t[:200] or 'tool_use_error' in t
                ev=dict(trace=r['trace_id'],source=r['source'],time=o['timestamp'],path=p,ok=not bad,text=t,line=i,held=t in mem or len(t)<MIN)
                (reads if n=='Read' else writes).append(ev)
out=[]
for e in reads:
    later=[w for w in writes if w['ok'] and w['path']==e['path'] and w['source']==e['source'] and w['time']>e['time']]
    out.append(dict(trace=e['trace'],time=e['time'],file=re.split(r'[/\\]',e['path'])[-1],auto_memory=bool(re.search(r'[/\\]memory[/\\]',e['path'])),returned_text=e['ok'],text_in_container=e['held'],changed_later=bool(later),changed_same_run=any(w['trace']==e['trace'] for w in later),changed_other_run=any(w['trace']!=e['trace'] for w in later)))
for w in out: print(*w.values())
with open('memory_reads.csv','w',newline='') as f: c=csv.DictWriter(f,out[0].keys()); c.writeheader(); c.writerows(out)
ok=[o for o in out if o['returned_text']]
S=lambda k,X:sum(o[k] for o in X)
print('reads',len(out),'traces',len({o['trace'] for o in out}),'found',len(ok),'in',len({o['trace'] for o in ok}),'missing',len(out)-len(ok),'held',S('text_in_container',out))
for nm,X in(('found',ok),('missing',[o for o in out if not o['returned_text']]),('found auto-memory',[o for o in ok if o['auto_memory']])): print(nm,len(X),{k:S(k,X) for k in('changed_later','changed_same_run','changed_other_run')})
