"""Part D: does the same memory search give the same notes after more notes are added? Public LoCoMo data."""
import json,re,os,numpy as np,csv
from memory import emb,M
D=json.load(open(M+'/locomo10.json')); out=[]
for d in D:
    ses=sorted((k for k in d['observation']),key=lambda k:int(re.search(r'\d+',k)[0])); T=[];S=[]
    for k in ses:
        n=int(re.search(r'\d+',k)[0])
        for who,obs in d['observation'][k].items():
            for o in obs: T.append(o[0]); S.append(n)
    S=np.array(S); E=np.array([emb(t) for t in T]); last=S.max()
    for q in d['qa']:
        ev=[int(x) for x in re.findall(r'D(\d+):',' '.join(map(str,q.get('evidence',[]))))]
        if q['category']==5 or not ev: continue
        t=max(ev); s=E@emb(q['question']); top=lambda m:[i for i in np.lexsort((np.arange(len(s)),-np.round(s,5))) if m[i]][:5]
        a,b=top(S<=t),top(S<=last); out.append(dict(conv=d['sample_id'],category=q['category'],read_session=t,last_session=int(last),notes_then=int((S<=t).sum()),notes_end=len(T),changed=set(a)!=set(b),new_notes=len(set(b)-set(a)),top1_changed=a[0]!=b[0]))
w=csv.DictWriter(open('locomo_results.csv','w',newline=''),out[0].keys()); w.writeheader(); w.writerows(out)
L=[o for o in out if o['read_session']<o['last_session']]; f=lambda X,k:f"{sum(o[k] for o in X)}/{len(X)}={np.mean([o[k] for o in X]):.3f}"
print('questions',len(out),'| all changed',f(out,'changed'),'| with later sessions',f(L,'changed'),'top1',f(L,'top1_changed'),'mean new',np.mean([o['new_notes'] for o in L]),'notes total',sum({o['conv']:o['notes_end'] for o in out}.values()))
