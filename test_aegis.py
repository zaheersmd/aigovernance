import unittest
import server as s

class Governance(unittest.TestCase):
    def setUp(self):
        self.d=s.sqlite3.connect(':memory:')
        self.addCleanup(self.d.close)
        self.d.row_factory=s.sqlite3.Row
        s.setup(self.d,False)
        for name in ('A','B'):
            c=self.call('company',name=name)['id']
            self.call('register',c=c,name='Bot',owner='Team',risk='Low')
        self.admin=self.call('rotate',c=1)['token']
        self.key=self.call('rotate',c=1,a=1)['token']
        self.other=self.call('rotate',c=2,a=2)['token']
    def call(self,path,key=s.ADMIN,**x):
        return s.dispatch(self.d,'/'+path,key,x)
    def check(self,action='Send email'):
        return self.call('evaluate',self.key,action=action,detail='Template 7 for customer 23')
    def approved(self):
        r=self.check()['request']
        self.call('review',self.admin,c=1,status='Approved',request=r)
        return r
    def test_isolation(self):
        state=self.call('state',self.admin)
        self.assertEqual(len(state['companies']),1)
        for table in ('agents','events','rules'):
            self.assertTrue(all(row['c']==1 for row in state[table]))
        with self.assertRaises(ValueError):self.call('pause',self.admin,c=2,paused=True)
        with self.assertRaises(ValueError):self.call('state',self.key)
        with self.assertRaises(ValueError):self.call('rotate',self.admin,c=1,a=2)
    def test_modes(self):
        for action,expected in [('Send email','Review'),('Read records','Allow'),('Delete records','Block'),('Unknown','Block')]:
            self.assertEqual(self.check(action)['decision'],expected)
    def test_single_use(self):
        r=self.approved()
        with self.assertRaises(ValueError):self.call('redeem',self.other,request=r)
        for expected in ('Allow','Block'):
            self.assertEqual(self.call('redeem',self.key,request=r)['decision'],expected)
    def test_pauses(self):
        for a in (1,None):
            r=self.approved()
            self.call('pause',c=1,a=a,paused=True)
            self.assertEqual(self.check('Read records')['decision'],'Block')
            self.call('pause',c=1,a=a,paused=False)
            self.assertEqual(self.call('redeem',self.key,request=r)['decision'],'Block')
    def test_rule_change(self):
        r=self.approved()
        self.call('rule',c=1,action='Send email',mode='Block')
        self.assertEqual(self.call('redeem',self.key,request=r)['decision'],'Block')
        self.assertEqual(self.check()['decision'],'Block')
    def test_mock(self):
        r=self.call('simulate',c=1,a=1,action='Send email',detail='Test')['request']
        self.call('review',c=1,status='Approved',request=r)
        with self.assertRaises(ValueError):self.call('redeem',self.key,request=r)
    def test_rotation(self):
        self.call('rotate',c=1,a=1)
        with self.assertRaises(ValueError):self.check()

if __name__=='__main__':unittest.main()
