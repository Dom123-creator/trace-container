"""Part B. New process, network blocked, no model. Runs the agent's code again from containers only."""
import sys,json,socket
def _no(*a,**k): raise RuntimeError('network blocked')
socket.socket.connect=_no
import agent
from memory import Memory
from container2 import *
class Stop(Exception): pass
class World:
    def __init__(s,r,memory=None,clock=None,partial=False):
        s.r=r; s.ev=iter(r['events']); s.mem=Memory(memory if memory is not None else r['start']); s.clk=clock; s.partial=partial; s.live_memory=memory is not None; s.n=0; s.models=0
    def next(s,kind):
        e=next(s.ev,None); s.n+=1
        if e is None or e['kind']!=kind: raise Stop(f'step {s.n}: the code asked for {kind}; the record has {e and e["kind"]}')
        return e
    def clock(s): e=s.next('clock'); return s.clk or e['value']
    def ticket(s): return s.next('ticket')['value']
    def model(s,m,tools):
        e=s.next('model')
        if MARK in e['answer'] or any(MARK in t for _,t in e['request']): raise Stop(f'step {s.n}: erased')
        if m!=e['request'] or tools!=e['tools']: raise Stop(f'step {s.n}: new model request, no saved answer')
        s.models+=1; return e['answer']
    def lookup(s,x):
        e=s.next('tool')
        if e['input']!=x: raise Stop(f'step {s.n}: new tool request')
        return e['result']
    def search(s,q):
        e=s.next('memory_read')
        if s.partial: return e['notes']
        h=s.mem.search(q)          # the search itself is run again on the saved start memory
        if not s.live_memory and h!=e['notes']: raise Stop(f'step {s.n}: search gave other notes')
        return h
    def save(s,t):
        e=s.next('memory_write'); w=s.mem.save(t,s.r['run'])
        if not s.live_memory and not s.partial and (w['op'],w['before'],w['after'])!=(e['op'],e['before'],e['after']): raise Stop(f'step {s.n}: memory write differs')
def replay(r,**k):
    a={x:k.pop(x) for x in('prompt','final') if x in k}; w=World(r,**k)
    try: res=agent.run(w,r['request'],**a)
    except Stop as e: return dict(ok=False,why=str(e),step=w.n,models=w.models)
    return dict(ok=next(w.ev,None) is None,why='' ,same_result=res==r['result'],same_end=w.mem.notes==r['end'],models=w.models,result=res)
if __name__=='__main__':
    d=sys.argv[1]; pub=Ed25519PublicKey.from_public_bytes(open(d+'/pub','rb').read()); today=json.load(open(d+'/today.json')); out=[]
    before=sha(open(d+'/today.json','rb').read())
    for c in json.load(open(sys.argv[2])):
        part=c['manifest']['status']=='partial'; r=rebuild(c,pub); x=dict(run=r['run'],kind=r['kind'],record=sha(J(r)))
        if part: x['partial']=replay(r,partial=True)
        else:
            x.update(B1=replay(r),B2=replay(r,memory=today),B3=replay(r,clock='2027-01-01T09:00:00.000000'),B4=replay(r,prompt=agent.PROMPT.replace('shipping desk','shipping office')),
                     B5=replay(r,final=lambda t,a:f'Ticket {t}: {a.strip()}'))
        out.append(x)
    assert sha(open(d+'/today.json','rb').read())==before      # replay never writes to the memory in use now
    print(json.dumps(out))
