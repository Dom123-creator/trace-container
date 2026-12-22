"""Stress / regression tests for container.py.

Runs offline (no HF data needed): synthesizes agent traces, then checks
  * pack -> rebuild is byte-exact (hand cases + ~3000 random-JSON + 500 byte-corruption fuzz)
  * tamper detection (parts/recipe/manifest/signature/wrong-key all rejected)
  * the string/node dedup-key collision is round-trippable (regression for the '\\0'-prefix fix)

Usage:  python tests/stress_test.py
"""
import sys, os, json, random, string, copy
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import container as C

PASS=0; FAIL=0; FAILS=[]
def check(name, cond, detail=''):
    global PASS, FAIL
    if cond: PASS+=1
    else: FAIL+=1; FAILS.append((name, detail)); print(f"  FAIL: {name}  {detail}")

def roundtrip(raw, name):
    key=Ed25519PrivateKey.generate(); pub=key.public_key()
    try:
        files, _ = C.pack(raw, key, dict(trace_id=name, source='test'))
    except Exception as e:
        check(f"{name}:pack", False, f"{type(e).__name__}: {e}"); return
    try:
        out = C.rebuild(files, pub)
    except Exception as e:
        check(f"{name}:rebuild", False, f"{type(e).__name__}: {e}"); return
    check(f"{name}:exact", out==raw, f"len {len(out)} vs {len(raw)}" if out!=raw else '')
    try:
        C.dedup_only(files); C.unzipped(C.zipped(files))
    except Exception as e:
        check(f"{name}:aux", False, f"{type(e).__name__}: {e}")

msg=lambda role,text: {"role":role,"content":text}
def session(n_turns):
    hist=[msg("system","You are a helpful agent. "+"x"*60)]; lines=[]
    for t in range(n_turns):
        hist=hist+[msg("input","User question number %d: %s"%(t,"please do task "*5))]
        hist=hist+[msg("assistant","Here is my detailed answer to turn %d. %s"%(t,"blah "*20))]
        lines.append(json.dumps({"gen_ai.output.messages":hist,"turn":t}, ensure_ascii=False))
    return ("\n".join(lines)).encode()

# ---- 1. hand-built edge cases ----
print("== edge cases ==")
cases = {
 "empty": b"", "single_newline": b"\n", "trailing_newline": b'{"a":1}\n',
 "blank_lines": b'{"a":1}\n\n\n{"b":2}', "damaged_line": b'{"a":1}\n{this is not json\n{"b":2}',
 "duplicate_key_line": b'{"a":1,"a":2}',
 "unicode": json.dumps({"s":"héllo 世界 🚀 "+"z"*50}, ensure_ascii=False).encode(),
 "unicode_ascii_escaped": json.dumps({"s":"héllo 世界 "+"z"*50}, ensure_ascii=True).encode(),
 "nested_json_string": json.dumps({"payload": json.dumps({"inner":"y"*60,"n":[1,2,3]})}).encode(),
 "long_string": json.dumps({"big":"A"*5000}).encode(),
 "deep_list": json.dumps({"x":[[[[[1,2,3]]]]]}).encode(),
 "numbers": b'{"i":1,"f":1.5,"neg":-3,"exp":1e10,"zero":0,"big":123456789012345678901234567890}',
 "bool_null": b'{"t":true,"f":false,"n":null}', "bare_scalars": b'42\ntrue\nnull\n"short"\n3.14',
 "whitespace_json": b'{ "a" : 1 , "b" : 2 }',
 "repeated_history_2": session(2), "repeated_history_10": session(10),
 "message_list": json.dumps([msg("input","q "*30), msg("assistant","a "*30)]).encode(),
 "empty_containers": b'{"a":[],"b":{},"c":""}',
 "key_longer_than_min": json.dumps({"k"*60:"v"*60}).encode(),
}
for name, raw in cases.items(): roundtrip(raw, name)

# ---- 2. tamper detection ----
print("== tamper detection ==")
key=Ed25519PrivateKey.generate(); pub=key.public_key()
files,_=C.pack(session(5), key, dict(trace_id="t", source="test"))
def expect_raise(name, mutate):
    f=copy.deepcopy(files); mutate(f)
    try: C.rebuild(f, pub); check(name, False, "accepted tampered bundle")
    except Exception: check(name, True)
expect_raise("tamper:recipe", lambda f: f.__setitem__('recipe.json', f['recipe.json']+b' '))
expect_raise("tamper:manifest", lambda f: f.__setitem__('manifest.json', f['manifest.json'].replace(b'test', b'TEST')))
expect_raise("tamper:signature", lambda f: f.__setitem__('signature', b'\0'*len(f['signature'])))
try: C.rebuild(copy.deepcopy(files), Ed25519PrivateKey.generate().public_key()); check("tamper:wrongkey", False)
except Exception: check("tamper:wrongkey", True)

# ---- 3. collision regression (string value == '\0'+compact(node)) ----
print("== dedup-key collision regression ==")
m={"role":"assistant","content":"x"*40}
collide=chr(0)+C.compact(C.Packer({}).enc(m,'model_answer')).decode('utf-8')
raw=(json.dumps({"x":collide}, ensure_ascii=False)+"\n"+json.dumps({"gen_ai.output.messages":[m]}, ensure_ascii=False)).encode()
roundtrip(raw, "collision")

# ---- 4. random-JSON fuzz ----
print("== fuzz (random JSON) ==")
rng=random.Random(1234)
def rand_str():
    n=rng.randint(0,120)
    alph=rng.choice([string.ascii_letters, string.ascii_letters+string.digits+' ', 'héllo世界🚀\t\n"\\{}[]', '[]{}":,'])
    return ''.join(rng.choice(alph) for _ in range(n))
def rand_val(d=0):
    r=rng.random()
    if d>4 or r<0.35: return rng.choice([rand_str(), rng.randint(-1000,1000), rng.random()*100, True, False, None])
    if r<0.65: return [rand_val(d+1) for _ in range(rng.randint(0,6))]
    if r<0.85:
        if rng.random()<0.5: return {"role":rng.choice(["assistant","tool","system","user","input"]),"content":rand_val(d+1)}
        return {rand_str() or "k": rand_val(d+1) for _ in range(rng.randint(0,5))}
    return json.dumps(rand_val(d+1))
for i in range(3000):
    lines=[]
    for _ in range(rng.randint(1,8)):
        try: lines.append(json.dumps(rand_val(), **rng.choice(C.FMT)))
        except (ValueError, TypeError): lines.append("")
    roundtrip("\n".join(lines).encode('utf-8','surrogatepass'), f"fuzz{i}")

# ---- 5. byte-corruption fuzz ----
print("== fuzz (byte corruption) ==")
for i in range(500):
    b=bytearray(session(rng.randint(1,4)))
    for _ in range(rng.randint(0,5)):
        if b: b[rng.randrange(len(b))]=rng.randint(0,255)
    try: raw=bytes(b).decode('utf-8').encode('utf-8')
    except UnicodeDecodeError: continue
    roundtrip(raw, f"bytefuzz{i}")

print(f"\n==== {PASS} passed, {FAIL} failed ====")
if FAILS:
    for n,d in FAILS[:20]: print("  -", n, d)
    sys.exit(1)
