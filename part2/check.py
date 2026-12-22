"""Parts A, B, D (own searches) and E. Uses /tmp/part2/stream.json made by stream.py."""
import json,os,sys,re,io,zipfile,subprocess,csv,glob,hashlib,zstandard
from collections import Counter
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from container2 import *
import agent
from memory import Memory
O=os.environ.get('OUT2','/tmp/part2'); d=json.load(open(O+'/stream.json')); runs=d['runs']; codes=d['code']; res={}
key=Ed25519PrivateKey.generate(); pub=key.public_key(); open(O+'/pub','wb').write(pub.public_bytes(Encoding.Raw,PublicFormat.Raw)); json.dump(runs[-1]['end'],open(O+'/today.json','w'))
V=dict(model='qwen2.5-1.5b-instruct-q4_k_m sha256:6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e',server='llama.cpp b13633',embedder='all-MiniLM-L6-v2 @ 1110a243',temperature=.7,agent_py=sha(open('agent.py','rb').read()),memory_py=sha(open('memory.py','rb').read()))
S=Salts(); C=[pack(r,V,key,S) for r in runs]
def separate(name,cs): json.dump(cs,open(f'{O}/{name}.json','w')); return json.loads(subprocess.run([sys.executable,'replay.py',O,f'{O}/{name}.json'],capture_output=True,text=True,check=True).stdout)
# A
rep=separate('containers',C)
res['A_runs']=len(runs); res['A_kinds']=Counter(r['kind'] for r in runs); res['A_steps']=sum(e['kind']=='model' for r in runs for e in r['events'])
res['A_exact_rebuild']=sum(x['record']==sha(J(r)) for x,r in zip(rep,runs))
res['A_end_equals_next_start']=f"{sum(a['end']==b['start'] for a,b in zip(runs,runs[1:]))}/{len(runs)-1}"
rd=[(r,n) for r in runs for e in r['events'] if e['kind']=='memory_read' for n in e['notes']]; wr=[e for r in runs for e in r['events'] if e['kind']=='memory_write']
res['A_notes_read']=len(rd); res['A_notes_read_with_source']=sum(bool(n['source']) for _,n in rd); res['A_notes_read_from_earlier_run']=sum(n['source'] not in('seed',r['run']) for r,n in rd); res['A_notes_read_from_same_run']=sum(n['source']==r['run'] for r,n in rd)
res['A_writes']=Counter(e['op'] for e in wr); res['A_unasked_writes']=sum(e['kind']=='memory_write' for r in runs if r['kind']!='save' for e in r['events'])
cust=lambda t:next((c for c in {r['customer'] for r in runs} if c in t),None)
res['A_write_replaced_other_customer']=sum(1 for e in wr if e['before'] and cust(e['before']['text']) and cust(e['before']['text'])!=cust(e['after']['text']))
def bad(c):
    try: verify(c,pub); return False
    except Exception: return True
e1=[]
for c in C:
    x=json.loads(json.dumps(c)); i=next(i for i,p in x['parts'].items() if p['kind']=='memory'); x['parts'][i]['text']+='!'; e1.append(bad(x))
res['A_edited_memory_refused']=sum(e1)
# B
hasread=[any(e['kind']=='memory_read' for e in r['events']) for r in runs]
for b in('B1','B2','B3','B4','B5'): res[b]=dict(completed=sum(x[b]['ok'] for x in rep),same_result=sum(x[b].get('same_result',False) for x in rep),stop_steps=Counter(x[b]['why'] for x in rep if x[b]['why']).most_common(6))
res['B1_same_end_memory']=sum(x['B1'].get('same_end',False) for x in rep); res['B1_model_answers_served']=sum(x['B1']['models'] for x in rep)
res['B2_of_runs_that_read_memory']=f"{sum(x['B2']['ok'] for x,h in zip(rep,hasread) if h)}/{sum(hasread)} completed"
half=len(runs)//2; res['B2_stopped_first_half_vs_second']=[f"{sum(not x['B2']['ok'] for x,h in list(zip(rep,hasread))[a:b] if h)}/{sum(hasread[a:b])}" for a,b in((0,half),(half,len(runs)))]
# D own searches on the final memory
T=Memory(runs[-1]['end']); q=[(e['query'],[n['text'] for n in e['notes']]) for r in runs for e in r['events'] if e['kind']=='memory_read']
res['D_own_searches']=len(q); res['D_own_changed']=sum([n['text'] for n in T.search(a)]!=b for a,b in q)
# E sizes
def zp(b):
    f=io.BytesIO(); z=zipfile.ZipFile(f,'w',zipfile.ZIP_DEFLATED,compresslevel=9); z.writestr('c.json',b); z.close(); return len(f.getvalue())
zs=lambda b:len(zstandard.ZstdCompressor(compression_params=zstandard.ZstdCompressionParameters.from_level(19,window_log=27,enable_ldm=True)).compress(b))
def share(C): # parts used by two or more runs move to one store
    n=Counter(i for c in C for i in c['parts']); st={}; new=[]
    for c in C:
        ext=[i for i in c['parts'] if n[i]>1]; st.update({i:c['parts'][i] for i in ext})
        new.append(sign(dict(body=c['body'],parts={i:p for i,p in c['parts'].items() if n[i]==1},external=ext),c['manifest']['versions'],key,status='full'))
    return new,st
N,st=share(C); by=lambda c:J(c).encode()
res['E_new_runs_KB']={k:[round(x/1e3,1) for x in(sum(f(by(c)) for c in C),sum(f(by(c)) for c in N)+f(by(st)))] for k,f in(('plain',len),('zip',zp),('zstd',zs))}
res['E_shared_rebuild']=sum(J(rebuild(c,pub,st))==J(r) for c,r in zip(N,runs))
sysid=next(i for i,p in st.items() if p['kind']=='prompt'); lost={i:p for i,p in st.items() if i!=sysid}; m=0
for c in N:
    try: rebuild(c,pub,lost)
    except Missing as e: m+=sysid in str(e)
res['E_missing_prompt_refused_by_name']=m
old=[]
for f in sorted(glob.glob(os.environ.get('OUT','/tmp/containers')+'/*.zip')):
    z=zipfile.ZipFile(f); old.append((json.loads(z.read('parts.json').decode('utf-8','surrogatepass')),z.read('recipe.json'),z.read('manifest.json')+z.read('signature')))
def old_sizes(group):
    n=Counter(t for p,_,_ in group for t in {x[1] for x in p if isinstance(x[1],str)}); idx={t:i for i,t in enumerate(t for t in n if n[t]>1)}
    en=lambda o:json.dumps(o,separators=(',',':'),ensure_ascii=False).encode('utf-8','surrogatepass'); r={}
    a=[en(p)+b+c for p,b,c in group]; s=[en([[k,{'shared':idx[v]} if isinstance(v,str) and v in idx else v] for k,v in p])+b+c for p,b,c in group]; store=en(list(idx))
    return dict(shared_parts=len(idx),**{k:[round(x/1e6,2) for x in(sum(map(f,a)),sum(map(f,s))+f(store))] for k,f in(('plain',len),('zip',zp),('zstd',zs))})
res['E_old_full_prompt_30_MB']=old_sizes(old[:30]); res['E_old_coding_14_MB']=old_sizes(old[30:])
# E erasing
notes=sorted({n['text'] for r in runs for n in r['start'] if n['source']=='seed' and any(c in n['text'] for c in codes.values())}); vals=list(codes.values())
has=lambda c,ws:any(w in p['text'] for p in c['parts'].values() for w in ws)
res['E_private_notes']=len(notes); res['E_containers_holding_a_code']=sum(has(c,vals) for c in C)
s1=[erase(c,pub,key,notes) for c in C]; res['E_step1_exact_note_left']=sum(has(c,notes) for c,_ in s1); L=[c for c,_ in s1 if has(c,vals)]; res['E_step1_code_still_there']=len(L)
res['E_step1_where']=Counter(k for c in L for k in {p['kind'] for p in c['parts'].values() if any(v in p['text'] for v in vals)})
res['E_step1_runs_that_answered_with_code']=sum(any(v in r['result'] for v in vals) for r in runs)
s2=[erase(c,pub,key,vals) for c,_ in s1]; P=[c for c,_ in s2]; res['E_step2_code_still_there']=sum(has(c,vals) for c in P)   # text only: random ids can hold the same digits
res['E_new_signature_ok']=sum(not bad(c) for c in P); res['E_old_signature_refused']=sum(bad(dict(c,signature=o['signature'])) for c,o in zip(P,C))
def untouched(o,c): t=[p for p in o['parts'].values() if not any(w in p['text'] for w in notes+vals)]; return all(pid(p) in c['parts'] and c['parts'][pid(p)]==p for p in t)
res['E_untouched_parts_equal']=sum(untouched(o,c) for o,c in zip(C,P)); res['E_parts_changed_mean']=round(sum(len(set(c['parts'])-set(o['parts'])) for o,c in zip(C,P))/len(C),1)
rp=separate('partial',P); res['E_partial_replay']=dict(completed=sum(x['partial']['ok'] for x in rp),stopped_at_gap=sum('erased' in x['partial']['why'] for x in rp),other=[x['partial']['why'] for x in rp if x['partial']['why'] and 'erased' not in x['partial']['why']])
json.dump(res,open('results_part2.json','w'),indent=1,ensure_ascii=False); print(json.dumps(res,indent=1,ensure_ascii=False))
w=csv.writer(open('replay_results.csv','w',newline='')); w.writerow(['run','kind']+[f'{b}_{k}' for b in('B1','B2','B3','B4','B5') for k in('completed','why')]); [w.writerow([x['run'],x['kind']]+[x[b][k] for b in('B1','B2','B3','B4','B5') for k in('ok','why')]) for x in rep]
