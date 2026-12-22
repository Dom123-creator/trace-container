"""Part C: compare the five settings."""
import csv,numpy as np,json
from collections import Counter,defaultdict
D=defaultdict(lambda:defaultdict(list)); orig={}
for r in csv.DictReader(open('effect_runs.csv')):
    if r['setting']=='original': orig[r['task']]=r['choice']
    else: D[r['task']][r['setting']].append(r['choice'])
K=['truck','train','plane','boat','unclear','none']; h=lambda x:np.array([x.count(k) for k in K])/len(x); tv=lambda a,b:abs(h(a)-h(b)).sum()/2
rng=np.random.default_rng(1); out={'tasks':len(D),'runs':sum(len(x) for t in D.values() for x in t.values())}
for s in('old_2','today','no_customer_note','no_unrelated_note'):
    obs=np.mean([tv(D[t]['old_1'],D[t][s]) for t in D]); n=0
    for _ in range(10000):
        v=[]
        for t in D: p=list(rng.permutation(D[t]['old_1']+D[t][s])); m=len(D[t]['old_1']); v.append(tv(p[:m],p[m:]))
        n+=np.mean(v)>=obs-1e-12
    out[s]=dict(mean_difference=round(float(obs),3),p=round((n+1)/10001,4),main_choice_changed=sum(Counter(D[t]['old_1']).most_common(1)[0][0]!=Counter(D[t][s]).most_common(1)[0][0] for t in D))
for s in('old_1','old_2','today','no_customer_note','no_unrelated_note'): out['same_as_first_answer_'+s]=f"{sum(c==orig[t] for t in D for c in D[t][s])}/{sum(len(D[t][s]) for t in D)}"
out['tasks_with_more_than_one_choice_in_old_20']=sum(len(set(D[t]['old_1']+D[t]['old_2']))>1 for t in D)
for t in D: print(t,'first:',orig[t],{s:dict(Counter(x)) for s,x in D[t].items()})
print(json.dumps(out,indent=1)); json.dump(out,open('results_effect.json','w'),indent=1)
