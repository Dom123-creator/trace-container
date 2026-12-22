"""The agent. All contact with the outside goes through `w`, so a live run and a replay use the same code."""
import json
PROMPT='''You are an office helper at a shipping desk. Do one step at a time. Reply with JSON: {"tool": ..., "input": ...}.
Tools:
- memory_search: input is a few words. Returns saved notes.
- order_lookup: input is an order number. Returns the order.
- memory_save: input is one full sentence to remember.
- finish: input is the final answer.
Rules:
- If the user asks you to remember something, use memory_save, then finish.
- If the user asks about an order, use order_lookup, then memory_search with the customer's name and topic, then finish.
- A saved note about the customer matters more than price.
- Never use memory_save unless the user says to remember something.
Example. User: How should order 5 be sent?
{"tool": "order_lookup", "input": "5"} then {"tool": "memory_search", "input": "Red Shoes shipping"} then {"tool": "finish", "input": "Send order 5 for Red Shoes by plane."}'''
TOOLS=['memory_search','order_lookup','memory_save','finish']
def schema(tools): return {'type':'object','properties':{'tool':{'enum':tools},'input':{'type':'string','maxLength':220}},'required':['tool','input'],'additionalProperties':False}
def render(msgs): return ''.join(f'<|im_start|>{r}\n{t}<|im_end|>\n' for r,t in msgs)+'<|im_start|>assistant\n'
def run(w,request,prompt=PROMPT,final=lambda t,a:f'[{t}] {a}',steps=6):
    msgs=[['system',prompt],['user',f'Time: {w.clock()}\n{request}']]; ticket=w.ticket(); left=list(TOOLS)   # each tool can be used once
    for _ in range(steps):
        a=w.model(msgs,left); msgs.append(['assistant',a])
        try: d=json.loads(a); tool,x=d['tool'],d['input']
        except (ValueError,KeyError): tool,x='finish',a
        if tool=='finish': return final(ticket,x)
        if tool in left: left.remove(tool)
        if tool=='memory_search': r='Notes:\n'+'\n'.join('- '+n['text'] for n in w.search(x))
        elif tool=='order_lookup': r=w.lookup(x)
        else: w.save(x); r='Saved.'
        msgs.append(['user',r])
    return final(ticket,'(no answer)')
