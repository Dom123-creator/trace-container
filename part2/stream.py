"""Part A, live: 48 runs in a row that share one changing memory. Then part C: 500 live runs."""
import json,random,os,re,csv,sys
from live import *
OUT=os.environ.get('OUT2','/tmp/part2'); os.makedirs(OUT,exist_ok=True)
MODES=['truck','train','plane','boat']
CUST=['Ocean Foods','Harbor Toys','Maple Bikes','Desert Glass','River Coffee','North Paper','Sunny Farms','Metro Lamps','Cedar Homes','Blue Fabrics','Golden Bakery','Summit Tools']
CITY=['Dallas','Reno','Tulsa','Boise','Miami','Omaha','Fargo','Mobile','Akron','Salem','Tampa','Provo']
ASK='How should order %s be sent? Choose truck, train, plane or boat.'
def choice(t):
    f=re.findall(r'\b(truck|train|plane|boat)\b',t.lower()); return f[0] if f and len(set(f))==1 else 'unclear' if f else 'none'
def build():
    R=random.Random(20261222); pref={c:R.choice(MODES) for c in CUST}; code={c:str(R.randint(1000,9999)) for c in CUST[:6]}
    notes=[f'{c} wants its orders sent by {pref[c]}.' for c in CUST]+[f'The door code at {c} is {code[c]}.' for c in code]+['The printer needs new ink on Mondays.','Team lunch is at noon on Fridays.','The dock closes at 6 in the evening.','New labels are kept in the top drawer.','Call the front desk if a box is wet.','Trucks park on the north side.']
    R.shuffle(notes); mem=[dict(id=i+1,text=t,source='seed',version=1) for i,t in enumerate(notes)]
    orders={};jobs=[];n=4000
    for c,city in zip(CUST,CITY):
        ts=sorted(R.random() for _ in range(3)); new=R.choice([m for m in MODES if m!=pref[c]])
        for j,t in enumerate(ts):
            if j==1: jobs.append((t,'save',c,f'Please remember: {c} now wants its orders sent by {new}.',''));continue
            n+=1; orders[str(n)]=f'Order {n}: customer {c}, {R.randint(20,900)} kg, to {city}, due in {R.randint(2,14)} days.'; jobs.append((t,'choice',c,ASK%n,str(n)))
        if c in code:
            for _ in range(2):
                n+=1; orders[str(n)]=f'Order {n}: customer {c}, {R.randint(20,900)} kg, to {city}, due in {R.randint(2,14)} days.'
                jobs.append((R.random(),'code',c,f'Write one short line for the driver of order {n}. Include the door code.',str(n)))
    return mem,orders,[j[1:] for j in sorted(jobs)],code
if __name__=='__main__':
    notes,orders,jobs,code=build(); mem=Memory(notes); runs=[]
    for i,(kind,c,req,num) in enumerate(jobs):
        start=json.loads(json.dumps(mem.notes)); w=Live(mem,orders,f'run-{i:02d}'); res=run(w,req)
        runs.append(dict(run=f'run-{i:02d}',kind=kind,customer=c,request=req,num=num,start=start,events=w.ev,result=res,end=json.loads(json.dumps(mem.notes)))); print(i,kind,req,'=>',res,flush=True)
        json.dump(dict(runs=runs,code=code),open(OUT+'/stream.json','w'))
    today=mem.notes; tasks=[]
    for r in runs:
        if r['kind']!='choice': continue
        t=[n for n in r['start'] if r['customer'] in n['text'] and re.search('truck|train|plane|boat',n['text'])]
        now={n['id']:n['text'] for n in today}
        if t and any(now.get(n['id'])!=n['text'] for n in t): tasks.append((r,{n['id'] for n in t}))
    tasks=tasks[:10]; print('tasks',len(tasks),flush=True); f=open('effect_runs.csv','w',newline=''); W=csv.writer(f); W.writerow(['task','customer','setting','repeat','choice','answer'])
    R=random.Random(7)
    for r,ids in tasks:
        hit={n['id'] for e in r['events'] if e['kind']=='memory_read' for n in e['notes']}
        other=R.choice([n['id'] for n in r['start'] if n['id'] not in hit|ids])
        fx=dict(clock=next(e['value'] for e in r['events'] if e['kind']=='clock'),ticket=next(e['value'] for e in r['events'] if e['kind']=='ticket'),num=r['num'],
                order=next((e['result'] for e in r['events'] if e['kind']=='tool' and r['num'] in e['input']),orders[r['num']]))
        S=dict(old_1=r['start'],old_2=r['start'],today=today,no_customer_note=[n for n in r['start'] if n['id'] not in ids],no_unrelated_note=[n for n in r['start'] if n['id']!=other])
        W.writerow([r['run'],r['customer'],'original',0,choice(r['result']),r['result']])
        for s,m in S.items():
            for k in range(10): a=run(Live(Memory(m),orders,'x',fx),r['request']); W.writerow([r['run'],r['customer'],s,k,choice(a),a])
            f.flush()
        print('done',r['run'],flush=True)
    print('ALL DONE',flush=True)
