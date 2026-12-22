"""Full trace container. Five parts: start, versions, outside facts, order, signature.
Text is stored once as a salted part, so a hash left behind after erasing cannot be used to guess the text."""
import json,hashlib,secrets,re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey,Ed25519PublicKey
sha=lambda b:hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
J=lambda o:json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False)
MARK='[erased]'
class Salts(dict):               # the same text gets the same part name across runs that share a store
    def __missing__(s,t): s[t]=secrets.token_hex(8); return s[t]
def pid(p): return sha(p['salt']+'\0'+p['text'])[:32]
def pack(r,versions,key,salts):
    parts={}
    def P(t,kind):
        p=dict(salt=salts[t],text=t); i=pid(p); parts.setdefault(i,dict(p,kind=kind)); return i
    N=lambda ns:[dict(n,text=P(n['text'],'memory')) for n in ns]
    ev=[]
    for e in r['events']:
        e=dict(e); k=e['kind']
        if k=='model': e['request']=[[a,P(t,'prompt' if a=='system' else 'model_answer' if a=='assistant' else 'input')] for a,t in e['request']]; e['answer']=P(e['answer'],'model_answer')
        elif k=='tool': e['input']=P(e['input'],'model_answer'); e['result']=P(e['result'],'tool_result')
        elif k=='memory_read': e['query']=P(e['query'],'model_answer'); e['notes']=N(e['notes'])
        elif k=='memory_write': e['input']=P(e['input'],'model_answer'); e['before']=N([e['before']])[0] if e['before'] else None; e['after']=N([e['after']])[0]
        ev.append(e)
    body=dict(run=r['run'],kind=r['kind'],customer=r['customer'],num=r['num'],request=P(r['request'],'input'),start_memory=N(r['start']),events=ev,result=P(r['result'],'model_answer'))
    return sign(dict(body=body,parts=parts),versions,key,status='full')
def sign(c,versions,key,**extra):
    m=dict(format='trace-container-test/2',versions=versions,body_sha256=sha(J(c['body'])),parts=sorted(c['parts']),external=sorted(c.get('external',[])),**extra)
    return dict(c,manifest=m,signature=key.sign(J(m).encode()).hex())
class Missing(Exception): pass
def verify(c,pub,store=None):
    m=c['manifest']; pub.verify(bytes.fromhex(c['signature']),J(m).encode())
    if sha(J(c['body']))!=m['body_sha256']: raise ValueError('body changed')
    parts=dict(c['parts'])
    for i in m['external']:
        if i not in (store or {}): raise Missing(f'shared part {i} is missing')
        parts[i]=store[i]
    if sorted(c['parts'])!=m['parts'] or any(pid(p)!=i for i,p in parts.items()): raise ValueError('part changed')
    return parts
def rebuild(c,pub,store=None):
    """Return the exact run record. End memory is not stored: it is worked out from the start memory and the writes."""
    p=verify(c,pub,store); T=lambda i:p[i]['text']; N=lambda ns:[dict(n,text=T(n['text'])) for n in ns]; b=c['body']; ev=[]; end={n['id']:n for n in N(b['start_memory'])}
    for e in b['events']:
        e=dict(e); k=e['kind']
        if k=='model': e['request']=[[a,T(t)] for a,t in e['request']]; e['answer']=T(e['answer'])
        elif k=='tool': e['input']=T(e['input']); e['result']=T(e['result'])
        elif k=='memory_read': e['query']=T(e['query']); e['notes']=N(e['notes'])
        elif k=='memory_write':
            e['input']=T(e['input']); e['before']=N([e['before']])[0] if e['before'] else None; e['after']=N([e['after']])[0]; end[e['after']['id']]=e['after']
        ev.append(e)
    return dict(run=b['run'],kind=b['kind'],customer=b['customer'],request=T(b['request']),num=b['num'],start=N(b['start_memory']),events=ev,result=T(b['result']),end=list(end.values()))
def erase(c,pub,key,words):
    """Replace each phrase everywhere it appears, rename the touched parts, and sign again as partial."""
    verify(c,pub); new={}; parts={}; n=0
    for i,p in c['parts'].items():
        t=p['text']
        for w in words: t=t.replace(w,MARK)
        q=dict(p) if t==p['text'] else dict(salt=secrets.token_hex(8),text=t,kind=p['kind']); n+=t!=p['text']; new[i]=pid(q); parts[new[i]]=q
    s=J(c['body'])
    for a,b in new.items():
        if a!=b: s=s.replace(a,b)
    return sign(dict(body=json.loads(s),parts=parts),c['manifest']['versions'],key,status='partial',erased_parts=n,replaces=sha(J(c['manifest']))),n
