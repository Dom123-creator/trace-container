import sys,glob,json,os,socket
def _no(*a,**k): raise RuntimeError('network blocked')
socket.socket.connect=_no
from container import *
d=sys.argv[1]; pub=Ed25519PublicKey.from_public_bytes(open(d+'/pub','rb').read()); out={}
def caught(files):
    try: rebuild(files,pub); return False
    except Exception: return True
for f in sorted(glob.glob(d+'/*.zip')):
    files=unzipped(open(f,'rb').read())
    try: got=rebuild(files,pub); err=''
    except Exception as e: got=None; err=repr(e)
    res=dict(exact=got==open(f[:-4]+'.raw','rb').read(),error=err)
    p=files['parts.json']; i=len(p)//2
    res['edit_caught']=caught({**files,'parts.json':p[:i]+bytes([p[i]^1])+p[i+1:]})
    parts=json.loads(p.decode('utf-8','surrogatepass'))
    j=next((k for k,x in enumerate(parts) if x[0]=='memory_read'),len(parts)//2); parts[j][1]=''
    res['erased_part_caught']=caught({**files,'parts.json':compact(parts)})
    out[os.path.basename(f)[:-4]]=res
print(json.dumps(out))
