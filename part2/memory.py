"""Searchable memory: notes with an embedding search. State is a plain list, so it can be saved exactly."""
import os,json,numpy as np,onnxruntime as ort
from tokenizers import Tokenizer
M=os.environ.get('MODEL_DIR','/tmp/m'); _t=Tokenizer.from_file(M+'/tokenizer.json');
try: _t.padding=None; _t.truncation=None      # tokenizers 1.x
except AttributeError: _t.no_padding(); _t.no_truncation()
_o=ort.SessionOptions(); _o.intra_op_num_threads=1; _s=ort.InferenceSession(M+'/minilm.onnx',_o); _c={}
def emb(t):
    if t not in _c:
        i=np.array([list(_t.encode(t).ids)[:256]]); a=np.ones_like(i)
        h=_s.run(None,{'input_ids':i,'attention_mask':a,'token_type_ids':np.zeros_like(i)})[0][0].mean(0); _c[t]=h/np.linalg.norm(h)
    return _c[t]
class Memory:
    def __init__(s,notes): s.notes=[dict(n) for n in notes]
    def search(s,q,k=3):
        v=emb(q); return [dict(n) for n in sorted(s.notes,key=lambda n:(-round(float(emb(n['text'])@v),5),n['id']))[:k]]
    def save(s,text,run):   # a note close to an old one replaces it; otherwise it is added
        v=emb(text); best=max(s.notes,key=lambda n:float(emb(n['text'])@v),default=None)
        if best and float(emb(best['text'])@v)>=.80:
            old=dict(best); best.update(text=text,source=run,version=best['version']+1); return dict(op='change',before=old,after=dict(best))
        n=dict(id=max([x['id'] for x in s.notes],default=0)+1,text=text,source=run,version=1); s.notes.append(n); return dict(op='add',before=None,after=dict(n))
