"""Trusted tool adapter. The example deliberately has no live business credentials."""
import hashlib
import json
import os
import secrets
import time
import httpx

def invoke(client, tool, *, operation, model, classification, action, summary, arguments):
    payload=json.dumps(dict(model=model,classification=classification,action=action,
                            arguments=arguments,summary=summary,operation=operation),
                       sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    binding=dict(operation=operation,fingerprint=hashlib.sha256(payload).hexdigest())
    def post(path,data):
        response=client.post(path,json=data)
        response.raise_for_status()
        result=response.json()
        if any(result.get(k)!=v for k,v in binding.items()):
            raise PermissionError('Mismatched decision')
        return result
    decision=post('/evaluate',dict(binding,action=action,model=model,
                                   classification=classification,detail=summary))
    if decision.get('decision')=='Review':
        request=decision['request']
        for _ in range(24):
            time.sleep(5)
            decision=post('/redeem',dict(binding,request=request))
            if decision.get('decision')!='Review':
                break
        if decision.get('action')!=action:
            raise PermissionError('No matching approval')
    if decision.get('decision')!='Allow':
        raise PermissionError('Tool denied')
    # Supply this ID to the downstream service for its own idempotency check.
    return tool(operation,json.loads(payload)['arguments'])

if __name__=='__main__':
    origin=os.environ['AEGIS_ORIGIN']
    if not origin.startswith('https://'):
        raise ValueError('HTTPS required')
    with httpx.Client(base_url=origin,timeout=8,trust_env=False,
                      headers={'Authorization':'Bearer '+os.environ['AEGIS_KEY']}) as client:
        invoke(client,lambda op,args: print('Authorized mock delivery',op),
               operation=secrets.token_hex(16),model='team/model-v1',
               classification='internal',action='Send email',
               summary='Welcome message for test account 253',
               arguments={'template':'welcome','account':253})

