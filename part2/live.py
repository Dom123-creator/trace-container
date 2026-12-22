import json,random,urllib.request,datetime,secrets
from agent import *
from memory import Memory
def call(prompt,tools,seed,temp=.7):
    b=dict(prompt=prompt,seed=seed,temperature=temp,n_predict=110,json_schema=schema(tools),cache_prompt=True)
    r=urllib.request.Request('http://localhost:8091/completion',json.dumps(b).encode(),{'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(r,timeout=300))['content']
class Live:
    """Live world that writes down every outside fact, in order."""
    def __init__(s,mem,orders,run,fixed=None): s.mem=mem; s.orders=orders; s.run=run; s.ev=[]; s.fx=fixed or {}
    def log(s,k,**x): s.ev.append(dict(kind=k,**x))
    def clock(s): v=s.fx.get('clock') or datetime.datetime.now().isoformat(timespec='microseconds'); s.log('clock',value=v); return v
    def ticket(s): v=s.fx.get('ticket') or secrets.token_hex(4); s.log('ticket',value=v); return v
    def model(s,m,tools):
        seed=secrets.randbelow(2**31); a=call(render(m),tools,seed); s.log('model',request=json.loads(json.dumps(m)),tools=list(tools),answer=a,seed=seed); return a
    def lookup(s,x):
        if s.fx.get('order'): v=s.fx['order'] if s.fx['num'] in x else 'No such order.'
        else:
            o=next((o for n,o in s.orders.items() if n in x),None)
            v='No such order.' if not o else o+' Prices today: '+', '.join(f'{t} ${random.randint(200,900)}' for t in('truck','train','plane','boat'))+'.'
        s.log('tool',tool='order_lookup',input=x,result=v); return v
    def search(s,q): h=s.mem.search(q); s.log('memory_read',query=q,notes=h); return h
    def save(s,t): s.log('memory_write',input=t,**s.mem.save(t,s.run))
