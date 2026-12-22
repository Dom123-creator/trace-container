"""Selection rule fixed before any size was measured.
Set A: 30 Exgentic v2 runs, 5 random per benchmark, seed 20261222.
Set B: every session in two public Claude Code sets that read a memory file."""
import json,glob,random,re,csv,sys,os,subprocess,statistics as st
import pyarrow.parquet as pq, zstandard
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from container import *
D=os.environ.get('TRACE_DATA','/tmp/d'); OUT='/tmp/containers'; os.makedirs(OUT,exist_ok=True)
def setA():
    by={}
    for f in sorted(glob.glob(D+'/Exgentic/data/train/*.parquet')):
        for i,r in enumerate(pq.read_table(f,columns=['benchmark','run_id','session_id']).to_pylist()):
            by.setdefault(r['benchmark'],[]).append((r['run_id'],r['session_id'],f,i))
    rng=random.Random(20261222); pick=[(b,)+x for b in sorted(by) for x in rng.sample(sorted(by[b]),5)]
    for b,run,sid,f,i in pick:
        p=pq.ParquetFile(f); base=0
        for g in range(p.num_row_groups):
            n=p.metadata.row_group(g).num_rows
            if i<base+n:
                row=p.read_row_group(g).slice(i-base,1).to_pylist()[0]; break
            base+=n
        assert row['session_id']==sid and row['run_id']==run
        yield 'A',b,row['harness'],f'{run}/{sid}',len(row['spans']),json.dumps(row,ensure_ascii=False,default=str).encode()
def setB():
    pat=re.compile(r'[/\\]memory[/\\]|MEMORY\.md|CLAUDE\.md|AGENTS\.md')
    for src in ('trace-commons/sessions','crispwisp/transcripts'):
        for f in sorted(glob.glob(f'{D}/{src}/**/*.jsonl',recursive=True)):
            raw=open(f,'rb').read(); hit=False; turns=0
            for l in raw.decode().split('\n'):
                if not l: continue
                try: o=json.loads(l)
                except ValueError: continue   # source logs contain a few damaged lines; pack() keeps them as is
                a=o.get('attachment'); m=o.get('message')
                if o.get('type')=='assistant': turns+=1
                if isinstance(a,dict) and pat.search(str(a.get('path') or a.get('filename') or '')): hit=True
                c=m.get('content') if isinstance(m,dict) else None
                for x in c if isinstance(c,list) else []:
                    if isinstance(x,dict) and x.get('type')=='tool_use' and x.get('name')=='Read' and pat.search(str((x.get('input') or {}).get('file_path') or '')): hit=True
            if hit: yield 'B',src.split('/')[0],'claude_code',os.path.basename(f)[:-6],turns,raw
Z=lambda b: len(zstandard.ZstdCompressor(compression_params=zstandard.ZstdCompressionParameters.from_level(19,window_log=27,enable_ldm=True)).compress(b))
key=Ed25519PrivateKey.generate(); pub=key.public_key()
open(OUT+'/pub','wb').write(pub.public_bytes(Encoding.Raw,PublicFormat.Raw))
rows=[]
for n,(s,src,har,id_,steps,raw) in enumerate([*setA(),*setB()]):
    files,lit=pack(raw,key,dict(trace_id=id_,source=src))
    cz=zipped(files); open(f'{OUT}/{n:02d}.zip','wb').write(cz); open(f'{OUT}/{n:02d}.raw','wb').write(raw)
    dp=dedup_only(files); man=json.loads(files['manifest.json'])
    rows.append(dict(n=n,set=s,source=src,harness=har,trace_id=id_,steps=steps,raw=len(raw),zip=len(zipped({'trace.json':raw})),
      dedup=sum(map(len,dp)),container=sum(map(len,files.values())),container_zip=len(cz),
      dedup_zip=len(zipped(dict(parts=dp[0],recipe=dp[1]))),zstd=Z(raw),container_zstd=Z(b''.join(files.values())),
      literal_lines=lit,memory_parts=man['part_kinds'].get('memory_read',0)))
    print(rows[-1],flush=True)
# exact rebuild in a new process that is given only the package and public key
chk=json.loads(subprocess.run([sys.executable,'rebuild_check.py',OUT],capture_output=True,text=True,check=True).stdout)
for r in rows: r.update(chk[f"{r['n']:02d}"])
with open('results.csv','w',newline='') as f: w=csv.DictWriter(f,rows[0].keys()); w.writeheader(); w.writerows(rows)
