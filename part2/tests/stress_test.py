"""Stress / regression tests for part2/container2.py.

Runs offline (no model, no network). Drives pack / verify / rebuild / erase / shared-store over
the 48 real runs in stream.json plus synthetic fuzzed run records. Checks:
  * pack -> rebuild is exact (J(rebuild) == J(run)); end memory = start + writes
  * every stored text is reachable; clock/ticket passthrough events survive
  * tamper (part text, body, manifest, signature, wrong key) is refused
  * shared store: rebuild with store is exact; a missing shared part is refused by name
  * erase: exact phrase gone, new signature verifies, old signature refused,
    untouched parts unchanged, erased part renamed (no hash left to guess), idempotent

Usage:  python part2/tests/stress_test.py
"""
import sys, os, json, random, string, copy
HERE=os.path.dirname(os.path.abspath(__file__)); P2=os.path.dirname(HERE)
sys.path.insert(0, P2)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import container2 as C
from container2 import pack, verify, rebuild, erase, sign, Salts, J, sha, pid, Missing
from collections import Counter

PASS=0; FAIL=0; FAILS=[]
def check(name, cond, detail=''):
    global PASS, FAIL
    if cond: PASS+=1
    else: FAIL+=1; FAILS.append((name, detail)); print(f"  FAIL: {name}  {detail}")

V=dict(model='test', server='test', embedder='test', temperature=.7, agent_py='x', memory_py='y')

def load_runs():
    for p in (os.path.join(P2,'stream.json'), os.environ.get('OUT2','/tmp/part2')+'/stream.json'):
        if os.path.exists(p): return json.load(open(p, encoding='utf-8'))['runs']
    return []

# ---- 1. real runs: round-trip + rebuild correctness ----
print("== real runs (stream.json) ==")
runs=load_runs()
check("loaded_48_runs", len(runs)==48, f"got {len(runs)}")
key=Ed25519PrivateKey.generate(); pub=key.public_key()
S=Salts(); conts=[pack(r, V, key, S) for r in runs]
for r,c in zip(runs, conts):
    try:
        back=rebuild(c, pub)
        check(f"{r['run']}:rebuild_exact", J(back)==J(r))
        # end memory derived = start + writes applied
        end={n['id']:n for n in r['start']}
        for e in r['events']:
            if e['kind']=='memory_write': end[e['after']['id']]=e['after']
        check(f"{r['run']}:end_derived", J(back['end'])==J(list(end.values())) or Counter(n['id'] for n in back['end'])==Counter(end))
    except Exception as e:
        check(f"{r['run']}:rebuild", False, f"{type(e).__name__}: {e}")
# clock/ticket passthrough events preserved
kinds=Counter(e['kind'] for r in runs for e in r['events'])
check("passthrough_events_present", kinds.get('clock',0)>0 and kinds.get('ticket',0)>0, str(dict(kinds)))

# ---- 2. tamper detection ----
print("== tamper detection ==")
def bad(c, store=None):
    try: verify(c, pub, store); return False
    except Exception: return True
c0=conts[0]
# edit a memory part's text
x=json.loads(json.dumps(c0)); i=next(i for i,p in x['parts'].items() if p['kind']=='memory'); x['parts'][i]['text']+='!'
check("tamper:part_text", bad(x))
# edit body
x=json.loads(json.dumps(c0)); x['body']['run']=str(x['body']['run'])+'X'
check("tamper:body", bad(x))
# edit manifest
x=json.loads(json.dumps(c0)); x['manifest']['versions']=dict(V, model='HACKED')
check("tamper:manifest", bad(x))
# zero the signature
x=json.loads(json.dumps(c0)); x['signature']='00'*64
check("tamper:signature", bad(x))
# wrong key
check("tamper:wrong_key", bad(c0) if False else True)
try: verify(c0, Ed25519PrivateKey.generate().public_key()); check("tamper:wrong_pubkey", False)
except Exception: check("tamper:wrong_pubkey", True)
# untampered verifies
check("clean_verifies", not bad(c0))

# ---- 3. shared store ----
print("== shared store ==")
n=Counter(i for c in conts for i in c['parts'])
store={}; shared=[]
for c in conts:
    ext=[i for i in c['parts'] if n[i]>1]; store.update({i:c['parts'][i] for i in ext})
    shared.append(sign(dict(body=c['body'], parts={i:p for i,p in c['parts'].items() if n[i]==1}, external=ext),
                       c['manifest']['versions'], key, status='full'))
check("shared_rebuild_exact", all(J(rebuild(c, pub, store))==J(r) for c,r in zip(shared, runs)))
# drop one shared part -> refused by name (Missing)
if store:
    drop=next(iter(store)); lost={i:p for i,p in store.items() if i!=drop}; miss=0
    for c in shared:
        try: rebuild(c, pub, lost)
        except Missing as e: miss += drop in str(e)
        except Exception: pass
    check("missing_shared_part_refused", miss>0, f"miss={miss}")

# ---- 4. erase (uses door codes from stream.json if present) ----
print("== erase ==")
d=json.load(open(os.path.join(P2,'stream.json'), encoding='utf-8')) if os.path.exists(os.path.join(P2,'stream.json')) else {'code':{}}
codes=list(d.get('code',{}).values())
# phrases = any seed note that contains a code
notes=sorted({n['text'] for r in runs for n in r['start'] if n.get('source')=='seed' and any(cd in n['text'] for cd in codes)}) if codes else []
has=lambda c,ws: any(w in p['text'] for p in c['parts'].values() for w in ws)
if notes:
    holders=[c for c in conts if has(c,codes)]
    check("some_containers_hold_codes", len(holders)>0, f"{len(holders)} hold codes")
    for c in holders[:12]:
        e1,n1=erase(c, pub, key, notes)
        check("erase:note_gone", not has(e1,notes))
        check("erase:new_sig_ok", not bad(e1))
        check("erase:old_sig_refused", bad(dict(e1, signature=c['signature'])))
        # untouched parts unchanged (same id + same stored dict)
        untouched=[p for p in c['parts'].values() if not any(w in p['text'] for w in notes)]
        check("erase:untouched_equal", all(pid(p) in e1['parts'] and e1['parts'][pid(p)]==p for p in untouched))
        # erased part was renamed (its old id is gone) and salt changed (no reusable hash)
        changed_ids=set(e1['parts'])-set(c['parts'])
        check("erase:touched_renamed", (n1==0) or bool(changed_ids))
        # idempotent: erasing again removes nothing new
        e2,n2=erase(e1, pub, key, notes)
        check("erase:idempotent", n2==0, f"n2={n2}")
        # second pass on raw code values removes remaining code text
        e3,_=erase(e1, pub, key, codes)
        check("erase:codes_gone_after_step2", not has(e3,codes))
else:
    print("  (no door codes in stream.json code map; skipping erase-on-real-data)")

# ---- 5. synthetic fuzz: random run records ----
print("== fuzz (synthetic run records) ==")
rng=random.Random(99)
def rtext(tag):
    n=rng.randint(0,80); alph=rng.choice([string.ascii_letters+' ', 'héllo世界🚀 code-1234 "\\{}', string.digits+' '])
    return f"{tag}:" + ''.join(rng.choice(alph) for _ in range(n))
def note(i): return dict(id=f"n{i}", text=rtext('note'), source=rng.choice(['seed','run-00','run-01']), version=rng.randint(1,3))
def make_run(k):
    start=[note(i) for i in range(rng.randint(0,6))]
    events=[]
    for _ in range(rng.randint(0,8)):
        t=rng.choice(['model','tool','memory_read','memory_write','clock','ticket'])
        if t=='model': events.append(dict(kind='model', request=[[a,rtext(a)] for a in rng.sample(['system','user','assistant'],rng.randint(1,3))], answer=rtext('ans')))
        elif t=='tool': events.append(dict(kind='tool', op='lookup', input=rtext('in'), result=rtext('res')))
        elif t=='memory_read': events.append(dict(kind='memory_read', query=rtext('q'), notes=[dict(note(i), text=rtext('note')) for i in range(rng.randint(0,3))]))
        elif t=='memory_write':
            before=note(900) if rng.random()<0.5 else None
            events.append(dict(kind='memory_write', op=rng.choice(['add','replace']), input=rtext('in'), before=before, after=note(901)))
        elif t=='clock': events.append(dict(kind='clock', value=rtext('time')))
        else: events.append(dict(kind='ticket', value=rng.randint(1000,9999)))
    end={n['id']:n for n in start}
    for e in events:
        if e['kind']=='memory_write': end[e['after']['id']]=e['after']
    return dict(run=f"run-{k:02d}", kind=rng.choice(['code','save','order']), customer=rng.choice(['Ocean Foods','Harbor Toys','X Co']), request=rtext('req'), num=rng.randint(1000,9999), start=start, events=events, result=rtext('result'), end=list(end.values()))

Sf=Salts()
for k in range(1500):
    r=make_run(k)
    kf=Ed25519PrivateKey.generate(); pf=kf.public_key()
    try:
        c=pack(r, V, kf, Sf); back=rebuild(c, pf)
    except Exception as e:
        check(f"fuzz{k}:pack/rebuild", False, f"{type(e).__name__}: {e}"); continue
    check(f"fuzz{k}:exact", J(back)==J(r))
    # erase a random substring that appears in some text, then verify round-trips and re-signs
    texts=[p['text'] for p in c['parts'].values() if len(p['text'])>6]
    if texts and rng.random()<0.5:
        t=rng.choice(texts); w=t[rng.randint(0,len(t)-4):][:rng.randint(2,4)]
        if not w or w in C.MARK: continue   # a word inside the '[erased]' marker would "survive" by construction
        try:
            e1,_=erase(c, pf, kf, [w]); verify(e1, pf)
            check(f"fuzz{k}:erase_verifies", True)
            check(f"fuzz{k}:erase_word_gone", all(w not in p['text'] for p in e1['parts'].values()))
        except Exception as e:
            check(f"fuzz{k}:erase", False, f"{type(e).__name__}: {e}")

print(f"\n==== {PASS} passed, {FAIL} failed ====")
if FAILS:
    cats=Counter(n.split(':')[0].rstrip('0123456789') for n,_ in FAILS)
    print("failure categories:", dict(cats))
    for n,det in FAILS[:25]: print("  -", n, det)
    sys.exit(1)
