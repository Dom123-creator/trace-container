"""Trace container: lossless, signed package for one agent run.

pack(raw)  -> {manifest.json, parts.json, recipe.json, signature}
rebuild()  -> the exact raw bytes, using only the package and a public key.
Nothing here calls a model, a tool, or a live memory store.
"""
import json, hashlib, io, zipfile, re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

MIN = 48  # strings shorter than this stay inline
FMT = [dict(separators=s, ensure_ascii=a) for s in ((',', ':'), (', ', ': ')) for a in (False, True)]
sha = lambda b: hashlib.sha256(b).hexdigest()
def compact(o): return json.dumps(o, separators=(',', ':'), ensure_ascii=False).encode('utf-8', 'surrogatepass')
def strict(s):
    def pairs(p):
        d = dict(p)
        if len(d) != len(p): raise ValueError('duplicate key')
        return d
    return json.loads(s, object_pairs_hook=pairs)
def fmt_of(text, obj):
    for i, f in enumerate(FMT):
        if json.dumps(obj, **f) == text: return i
    return None

# Encoded nodes: scalars and short strings as is; every list starts with a tag.
#  ["P",i] part i | ["J",fmt,node] string that is itself JSON | ["L",...] list
#  ["H",j,k,...] list = first k items of history list j, then new items
#  ["O",{..}] object | ["X",i] part i holds a whole raw line
class Packer:
    def __init__(s, kinds): s.parts=[]; s.idx={}; s.hist=[]; s.kinds=kinds
    def part(s, v, kind):
        key = ('s', v) if isinstance(v, str) else ('n', compact(v).decode('utf-8','surrogatepass'))
        if key not in s.idx: s.idx[key]=len(s.parts); s.parts.append([kind, v])
        elif s.parts[s.idx[key]][0]=='other': s.parts[s.idx[key]][0]=kind
        return s.idx[key]
    def enc(s, o, kind='other'):
        if isinstance(o, str):
            if len(o) < MIN: return o
            if o[0] in '[{':
                try: j=strict(o); f=fmt_of(o, j)
                except (ValueError, RecursionError): f=None
                if f is not None: return ['J', f, s.enc(j, kind)]
            return ['P', s.part(o, s.kinds.get(o, kind))]
        if isinstance(o, list):
            if len(o) and all(isinstance(m, dict) and 'role' in m for m in o):   # message history
                items=[['P', s.part(s.enc(m, s.role(m)), s.role(m))] for m in o]
                best=(0,-1)
                for j in range(len(s.hist)-1, max(-1,len(s.hist)-9), -1):
                    k=0
                    for a,b in zip(items, s.hist[j]):
                        if a!=b: break
                        k+=1
                    if k>best[0]: best=(k,j)
                s.hist.append(items)
                return ['H', best[1], best[0]]+[i[1] for i in items[best[0]:]]
            return ['L']+[s.enc(x, kind) for x in o]
        if isinstance(o, dict): return ['O', {k: s.enc(v, s.key(k, kind)) for k,v in o.items()}]
        return o
    def role(s, m): return {'assistant':'model_answer','tool':'tool_result','system':'instructions'}.get(m['role'],'input')
    def key(s, k, kind):
        return {'gen_ai.output.messages':'model_answer','gen_ai.tool.definitions':'tool_definitions',
                'gen_ai.system_instructions':'instructions','toolUseResult':'tool_result'}.get(k, kind)

class Unpacker:
    def __init__(s, parts): s.parts=parts; s.hist=[]
    def dec(s, n):
        if isinstance(n, list):
            t=n[0]
            if t=='P':
                v=s.parts[n[1]][1]; return v if isinstance(v,str) else s.dec(v)
            if t=='J': return json.dumps(s.dec(n[2]), **FMT[n[1]])
            if t=='L': return [s.dec(x) for x in n[1:]]
            if t=='O': return {k:s.dec(v) for k,v in n[1].items()}
            if t=='H':
                ids=(s.hist[n[1]][:n[2]] if n[2] else [])+n[3:]
                out=[s.dec(['P',i]) for i in ids]; s.hist.append(ids); return out
            raise ValueError(t)
        return n

def kinds_from_sessions(lines):
    """Label the text of memory reads, model answers and tool results in Claude Code logs."""
    k={}; mem=set()
    pat=re.compile(r'[/\\]memory[/\\]|MEMORY\.md|CLAUDE\.md|AGENTS\.md')
    def strings(o):
        if isinstance(o,str): yield o
        elif isinstance(o,list):
            for x in o: yield from strings(x)
        elif isinstance(o,dict):
            for x in o.values(): yield from strings(x)
    for o in lines:
        if not isinstance(o, dict): continue
        a=o.get('attachment')
        if isinstance(a,dict) and pat.search(str(a.get('path') or a.get('filename') or '')):
            for t in strings(a): k[t]='memory_read'
        m=o.get('message'); c=m.get('content') if isinstance(m,dict) else None
        if not isinstance(c,list): continue
        for x in c:
            if not isinstance(x,dict): continue
            if x.get('type')=='tool_use':
                i=x.get('input') or {}
                if x.get('name')=='Read' and pat.search(str(i.get('file_path') or '')): mem.add(x['id'])
            if x.get('type')=='tool_result':
                kind='memory_read' if x.get('tool_use_id') in mem else 'tool_result'
                for t in strings([x.get('content'), o.get('toolUseResult')]):
                    if k.get(t)!='memory_read': k[t]=kind
            elif m.get('role')=='assistant':
                for t in strings(x): k.setdefault(t,'model_answer')
    return k

def pack(raw, key, meta):
    text=raw.decode('utf-8'); lines=text.split('\n'); objs=[]
    for l in lines:
        try: objs.append(strict(l))
        except (ValueError, RecursionError): objs.append(None)
    p=Packer(kinds_from_sessions(objs)); recipe=[]; literal=0
    for l,o in zip(lines,objs):
        f=fmt_of(l,o) if isinstance(o,(dict,list)) else None
        if f is None and l=='' : recipe.append('')
        elif f is None: literal+=1; recipe.append(['X', p.part(l,'other')])
        else: recipe.append(['J', f, p.enc(o)])
    P,R=compact(p.parts),compact(recipe)
    counts={}
    for kind,_ in p.parts: counts[kind]=counts.get(kind,0)+1
    man=dict(format='trace-container-test/1', **meta, trace_sha256=sha(raw), trace_bytes=len(raw),
             parts_sha256=sha(P), recipe_sha256=sha(R), part_kinds=counts)
    M=compact(man)
    return {'manifest.json':M,'parts.json':P,'recipe.json':R,'signature':key.sign(M)}, literal

def dedup_only(files):  # same parts and recipe; no labels, manifest or signature
    return compact([v for _,v in json.loads(files['parts.json'].decode('utf-8','surrogatepass'))]), files['recipe.json']

def rebuild(files, pub):
    pub.verify(files['signature'], files['manifest.json'])          # raises if changed
    man=json.loads(files['manifest.json'])
    for n in ('parts','recipe'):
        if sha(files[n+'.json'])!=man[n+'_sha256']: raise ValueError(n+' changed after signing')
    u=Unpacker(json.loads(files['parts.json'].decode('utf-8','surrogatepass')))
    out=[]
    for n in json.loads(files['recipe.json'].decode('utf-8','surrogatepass')):
        out.append(n if n=='' else u.parts[n[1]][1] if n[0]=='X' else u.dec(n))
    raw='\n'.join(out).encode('utf-8')
    if sha(raw)!=man['trace_sha256']: raise ValueError('rebuilt trace does not match')
    return raw

def zipped(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,d in files.items(): z.writestr(n,d)
    return b.getvalue()
def unzipped(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z: return {n:z.read(n) for n in z.namelist()}
