"""Integration checks against an isolated local database and a mock SSO verifier."""
import concurrent.futures
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from service import create_app, connect
from control import principal
from guarded_client import invoke

URL = 'https://aegis.test'
OP, REVIEW, ROOT = 'aegis-1-operator', 'aegis-1-reviewer', 'aegis-platform'

def verify(cookie):
    return principal('test-user',cookie.removeprefix('groups='))

class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'control.db'
        self.http = self.enterContext(TestClient(create_app(self.path, URL, verify),base_url=URL))
        for name in ('One','Two'):
            self.send('/company',ROOT,name=name)
        self.send('/register',OP,c=1,name='Bot',risk='High',owner='Team')
        self.key=self.send('/rotate',OP,c=1,a=1)['token']
        self.binding=dict(operation='ab'*12,fingerprint='0'*64)
        self.data=dict(self.binding,action='Send email',classification='internal',model='v1',detail='Test')

    def send(self,path,role,code=200,**body):
        r=self.http.post(path,json=body,headers={'Origin':URL,'X-Aegis':'console','Cookie':'groups='+role})
        self.assertEqual(r.status_code,code,r.text[:200])
        return r.json()

    def machine(self,path='/evaluate',body=None,code=200):
        r=self.http.post(path,json=body or self.data,headers={'Authorization':'Bearer '+self.key})
        self.assertEqual(r.status_code,code,r.text[:200])
        return r.json()

    def grant(self,quota=2,mode='Review'):
        self.send('/limits',OP,c=1,a=1,actions=['Send email'],model='v1',quota=quota)
        self.send('/rule',OP,c=1,action='Send email',mode=mode)

    def approved(self):
        self.grant()
        r=self.machine()
        self.assertEqual(r['decision'],'Review')
        self.send('/review',REVIEW,c=1,status='Approved',request=r['request'])
        return dict(self.binding,request=r['request'])

    def test_auth(self):
        for role in ['unknown',OP+','+REVIEW,'aegis-999-operator']:
            self.send('/state',role,403)
        self.assertEqual(self.http.post('/state',json={},headers={'X-Auth-Request-User':'root'}).status_code,403)
        self.assertEqual(self.http.post('/evaluate',json={}).status_code,403)
        self.send('/state',OP,413,x='a'*9000)

    def test_scope(self):
        self.send('/rotate',OP,403,c=1)
        self.send('/rotate','aegis-2-operator',403,c=2,a=1)
        self.send('/limits',OP,403,c=2,a=1)
        self.send('/review',ROOT,403,c=1)
        self.send('/review',OP,403,c=1)
        self.send('/pause',REVIEW,403,c=1,paused=True)
        self.send('/revoke','aegis-1-auditor',403,c=1,a=1)
        state=self.send('/state','aegis-2-auditor')
        self.assertEqual(state['agents'],[])
        self.assertEqual(len(state['companies']),1)
        self.assertTrue(all(e['c']==2 for e in self.send('/history','aegis-2-auditor')['events']))

    def test_default_and_grants(self):
        self.assertEqual(self.machine()['decision'],'Block')
        self.grant()
        for key,value in [('model','v2'),('classification','restricted'),('action','Export data')]:
            self.assertEqual(self.machine(body={**self.data,key:value})['decision'],'Block')

    def test_quota(self):
        self.grant(1,'Allow')
        self.assertEqual(self.machine()['decision'],'Allow')
        self.assertEqual(self.machine()['decision'],'Block')
        self.assertEqual(self.machine(body=dict(self.data,operation='b'*16))['decision'],'Block')

    def test_binding_and_race(self):
        b=self.approved()
        self.assertEqual(self.machine('/redeem',dict(b,fingerprint='a'*64))['decision'],'Block')
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            outcomes=list(pool.map(lambda _:self.machine('/redeem',b)['decision'],range(4)))
        self.assertEqual(outcomes.count('Allow'),1)

    def test_revoke(self):
        b=self.approved()
        self.send('/revoke',OP,c=1,a=1)
        self.machine('/redeem',b,403)
        self.key=self.send('/rotate',OP,c=1,a=1)['token']
        self.assertEqual(self.machine('/redeem',b)['decision'],'Block')

    def test_expiration(self):
        b=self.approved()
        with patch('server.now',return_value=int(time.time())+86401):
            self.assertEqual(self.machine('/redeem',b)['decision'],'Block')
        with patch('server.now',return_value=int(time.time())+31*86400):
            self.machine(code=403)

    def test_audit(self):
        db=connect(self.path)
        self.addCleanup(db.close)
        for sql in ("UPDATE events SET actor='other'","DELETE FROM events"):
            with self.assertRaises(sqlite3.IntegrityError):db.execute(sql)
            db.rollback()
        self.assertIn('operator:test-user',[r['actor'] for r in self.send('/history',OP)['events']])

    def test_shell(self):
        self.assertEqual(self.http.get('/ready').status_code,200)
        self.assertIn('aegis_decisions',self.http.get('/metrics').text)
        self.assertIn('data-sso="true"',self.http.get('/',headers={'Cookie':'groups='+OP}).text)
        self.assertEqual(self.http.get('/server.py').status_code,404)

    def test_snapshot_restore(self):
        from backup import snapshot
        self.grant()
        self.machine()
        copy=self.path.with_name('restore.db')
        snapshot(self.path,copy)
        with self.assertRaises(FileExistsError):
            snapshot(self.path,copy)
        with TestClient(create_app(copy,URL,verify),base_url=URL) as restored:
            r=restored.post('/state',json={},headers={'Origin':URL,'X-Aegis':'console','Cookie':'groups='+OP})
            self.assertEqual(r.status_code,200)
            self.assertEqual(len(r.json()['requests']),1)
            self.assertEqual(r.json()['agents'][0]['limits']['model'],'v1')

    def test_read_during_write(self):
        db=connect(self.path)
        self.addCleanup(db.close)
        db.execute('BEGIN IMMEDIATE')
        db.execute("UPDATE companies SET name='Uncommitted' WHERE id=1")
        self.assertEqual(self.send('/state',OP)['companies'][0]['name'],'One')

    def test_grant_change_cancels_review(self):
        binding=self.approved()
        self.send('/limits',OP,c=1,a=1,actions=[],quota=10,model='other')
        self.assertEqual(self.machine('/redeem',binding)['decision'],'Block')

    def test_adapter(self):
        self.grant(mode='Allow')
        self.http.headers['Authorization']='Bearer '+self.key
        calls=[]
        def run():
            return invoke(self.http,lambda op,args:calls.append(args),operation='c'*16,model='v1',
                          classification='public',action='Send email',summary='Test',arguments={'x':1})
        run()
        with self.assertRaises(PermissionError):run()
        self.assertEqual(calls,[{'x':1}])

