"""Run python gateway.py with AEGIS_KEY set to a test agent's gateway key."""
import json
import hashlib
import os
import time
from urllib.request import Request, urlopen

def post(path, payload):
    req = Request('http://127.0.0.1:8765/' + path, json.dumps(payload).encode(),
                  {'Authorization': 'Bearer ' + os.environ['AEGIS_KEY'],
                   'Content-Type': 'application/json'})
    with urlopen(req, timeout=5) as response:
        return json.load(response)

def send_invitation(account):
    # Trusted code determines the action and captures the operation once.
    if type(account) is not int or account < 1:
        raise ValueError('Invalid account')
    payload = json.dumps({'account': account, 'template': 'welcome'}, sort_keys=True)
    detail = f'Welcome message for account {account} / ' + hashlib.sha256(payload.encode()).hexdigest()
    action = 'Send email'
    result = post('evaluate', dict(action=action, detail=detail))
    if result.get('decision') == 'Review':
        print('Review this invitation in Approvals within two minutes.', flush=True)
        request = result['request']
        for _ in range(40):
            time.sleep(3)
            result = post('redeem', dict(request=request))
            if result.get('decision') != 'Review':
                break
        if (result.get('action'), result.get('detail')) != (action, detail):
            return False
    if result.get('decision') != 'Allow':
        return False
    # Only this branch can invoke the tool. The example has no external side effects.
    print('Authorized mock delivery', payload)
    return True

if __name__ == '__main__':
    if not send_invitation(253):
        print('Stopped without delivery')

