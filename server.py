"""Local AI governance console. Run python server.py."""
import hashlib, json, random, secrets, sqlite3, sys, time, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import closing

ROOT = Path(__file__).parent
DB = ROOT / 'aegis.db'
ADMIN = secrets.token_urlsafe(32)
ACTIONS = {'Read records':'Allow','Update records':'Review','Send email':'Review',
           'Export data':'Block','Issue refund':'Review','Delete records':'Block'}
now = lambda: int(time.time())
digest = lambda key: hashlib.sha256(key.encode()).hexdigest()

def setup(d, demo=True):
    d.executescript("""
    CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY,name TEXT UNIQUE,paused INTEGER DEFAULT 0,token TEXT,version INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS agents(id INTEGER PRIMARY KEY,c INTEGER,name TEXT,owner TEXT,risk TEXT,paused INTEGER DEFAULT 0,token TEXT,UNIQUE(c,name));
    CREATE TABLE IF NOT EXISTS rules(c INTEGER,action TEXT,mode TEXT,PRIMARY KEY(c,action));
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,c INTEGER,a INTEGER,ts INTEGER,action TEXT,result TEXT,detail TEXT,actor TEXT);
    CREATE INDEX IF NOT EXISTS timeline ON events(c,ts);
    CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY,c INTEGER,a INTEGER,ts INTEGER,action TEXT,detail TEXT,status TEXT,version INTEGER);
    """)
    if demo and not d.execute("SELECT 1 FROM companies").fetchone():
        rng=random.Random(12)
        for i,company in enumerate(['Northstar Labs','Vertex Health','Atlas Commerce','Orbit Finance']):
            c=create(d,company)
            for j in range([6,5,4,3][i]):
                name,owner=['Support Copilot|Customer Success','Invoice Processor|Finance','Research Assistant|Product','Recruiting Assistant|People Ops','Code Reviewer|Engineering','Sales Outreach|Sales'][j].split('|')
                a=d.execute("INSERT INTO agents(c,name,owner,risk,paused) VALUES(?,?,?,?,?)",
                    (c,name,owner,['Low','High','Medium','Medium','Low','High'][j],int(j==4 and i!=1))).lastrowid
                for day in range(30):
                    for _ in range(int((11+day%5*3)*rng.uniform(.45,1.6))):
                        ts=now()-day*86400-rng.randrange(86400)
                        action=rng.choice(['Read records']*13+['Export data','Send email','Update records'])
                        event(d,c,a,action,ACTIONS[action],'Sample activity','Demo',ts)
                if j in (1,3):
                    evaluate(d,c,a,'Issue refund' if j==1 else 'Send email',
                        'Order #'+str(8200+a)+' · $145 refund' if j==1 else 'Interview invitation · Candidate #'+str(310+a),'Demo')
    d.commit()

def create(d,name):
    c=d.execute("INSERT INTO companies(name) VALUES(?)",(name,)).lastrowid
    d.executemany("INSERT INTO rules VALUES(?,?,?)",[(c,k,v) for k,v in ACTIONS.items()])
    return c

def event(d,c,a,action,result,detail,actor,ts=None):
    d.execute("INSERT INTO events(c,a,ts,action,result,detail,actor) VALUES(?,?,?,?,?,?,?)",
              (c,a,ts or now(),action,result,detail,actor))

def require(test,message='Access denied'):
    if not test: raise ValueError(message)

def field(x,k,n=80):
    v=x.get(k)
    require(isinstance(v,str) and 0<len(v.strip())<=n,'Invalid '+k)
    return v.strip()

def evaluate(d,c,a,action,detail,actor):
    row=d.execute("""SELECT g.paused OR b.paused,b.version,r.mode FROM agents g JOIN companies b ON b.id=g.c
        LEFT JOIN rules r ON r.c=g.c AND r.action=? WHERE g.c=? AND g.id=?""",(action,c,a)).fetchone()
    require(row)
    paused,version,mode=row
    result='Block' if paused or not mode else mode
    reason='Paused' if paused else 'Company policy' if mode else 'Unknown action'
    response=dict(decision=result,reason=reason)
    if result=='Review':
        key=('live_' if actor=='Gateway' else 'test_')+secrets.token_urlsafe(18)
        d.execute("INSERT INTO requests VALUES(?,?,?,?,?,?,?,?)",(key,c,a,now(),action,detail,'Pending',version))
        response['request']=key
    event(d,c,a,action,result,reason+' · '+detail,actor)
    return response

def dispatch(d,path,key,x,identity=None):
    rows=lambda q,*args:[dict(r) for r in d.execute(q,args)]
    one=lambda q,*args: d.execute(q,args).fetchone()
    if path in ('/evaluate','/redeem'):
        g=one("SELECT id,c FROM agents WHERE token=?",digest(key))
        require(g)
        a,c=g
        if path=='/evaluate':
            return evaluate(d,c,a,field(x,'action'),field(x,'detail',240),'Gateway')
        r=one("SELECT * FROM requests WHERE id=? AND a=? AND c=?",field(x,'request'),a,c)
        require(r and r['id'].startswith('live_'))
        if r['status']!='Approved':
            return {'decision':'Review' if r['status']=='Pending' else 'Block'}
        require(r['ts']+86400>now())
        d.execute("UPDATE requests SET status='Used' WHERE id=?",(r['id'],))
        event(d,c,a,r['action'],'Redeemed',r['detail'],'Gateway')
        return dict(decision='Allow',action=r['action'],detail=r['detail'])
    if identity is None:
        admin=secrets.compare_digest(key.encode(),ADMIN.encode())
        scope=one("SELECT id FROM companies WHERE token=?",digest(key))
        require(admin or scope)
        actor='Group admin' if admin else 'Company admin'
    else:
        actor,tenant=identity
        admin=tenant is None
        scope=(tenant,)
    if path=='/state':
        where='' if admin else ' WHERE c='+str(scope[0])
        return dict(admin=admin,companies=rows('SELECT id,name,paused FROM companies'+where.replace(' c=',' id=')),
            agents=rows('SELECT id,c,name,owner,risk,paused FROM agents'+where),
            rules=rows('SELECT * FROM rules'+where),requests=rows("SELECT * FROM requests"+where+
            (" AND " if where else " WHERE ")+"status IN ('Pending','Approved') ORDER BY ts DESC"),
            events=rows("SELECT * FROM events"+where+" ORDER BY ts DESC,id DESC LIMIT 50000"))
    if path=='/company':
        require(admin)
        c=create(d,field(x,'name'))
        event(d,c,None,'Company created','Change','Default policies applied',actor)
        return dict(id=c)
    c=x.get('c')
    require(type(c)==int and (admin or c==scope[0]) and one('SELECT id FROM companies WHERE id=?',c))
    a=x.get('a')
    g=one('SELECT * FROM agents WHERE c=? AND id=?',c,a) if type(a)==int else None
    if path=='/register':
        risk=field(x,'risk')
        require(risk in ('Low','Medium','High'))
        a=d.execute("INSERT INTO agents(c,name,owner,risk) VALUES(?,?,?,?)",(c,field(x,'name'),field(x,'owner'),risk)).lastrowid
        event(d,c,a,'Agent registered','Change',risk+' risk',actor)
    elif path=='/rotate':
        token=secrets.token_urlsafe(32)
        if a is None:
            require(admin)
            d.execute("UPDATE companies SET token=? WHERE id=?",(digest(token),c))
        else:
            require(g)
            d.execute("UPDATE agents SET token=? WHERE id=?",(digest(token),a))
        event(d,c,a,'Key rotated','Change','Gateway' if a else 'Company admin',actor)
        return dict(token=token)
    elif path=='/simulate':
        require(g)
        return evaluate(d,c,a,field(x,'action'),field(x,'detail',240),'Simulation' if identity is None else actor+' (test)')
    elif path in ('/pause','/rule'):
        if path=='/pause':
            require(type(x.get('paused'))==bool)
            if a is None:
                d.execute("UPDATE companies SET paused=? WHERE id=?",(x['paused'],c))
            else:
                require(g)
                d.execute("UPDATE agents SET paused=? WHERE id=?",(x['paused'],a))
            event(d,c,a,'Paused' if x['paused'] else 'Resumed','Change','Agent' if a else 'Company',actor)
        else:
            action,mode=field(x,'action'),field(x,'mode')
            require(action in ACTIONS and mode in ('Allow','Review','Block'))
            d.execute("UPDATE rules SET mode=? WHERE c=? AND action=?",(mode,c,action))
            event(d,c,None,action,'Change','Policy set to '+mode,actor)
        d.execute("UPDATE companies SET version=version+1 WHERE id=?",(c,))
        d.execute("UPDATE requests SET status='Invalid' WHERE c=? AND status IN ('Approved','Pending')",(c,))
    elif path=='/review':
        status=field(x,'status')
        require(status in ('Approved','Rejected'))
        r=one("SELECT * FROM requests WHERE id=? AND c=? AND status='Pending'",field(x,'request'),c)
        require(r,'Request no longer pending')
        d.execute("UPDATE requests SET status=? WHERE id=?",(status,r['id']))
        event(d,c,r['a'],r['action'],status,r['detail'],actor)
    else: raise ValueError('Unknown operation')
    return {}

class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime='application/json'):
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        files={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
        if self.path not in files:return self.send(404,b'{}')
        name,mime=files[self.path]
        self.send(200,(ROOT/name).read_bytes(),mime)
    def do_POST(self):
        try:
            size=int(self.headers.get('Content-Length','0'))
            require(0<size<=4096)
            key=self.headers.get('Authorization','')
            require(key.startswith('Bearer ') and len(key)>10)
            x=json.loads(self.rfile.read(size))
            require(type(x)==dict)
            with closing(sqlite3.connect(DB)) as d, d:
                d.row_factory=sqlite3.Row
                d.execute('BEGIN IMMEDIATE')
                d.execute("UPDATE requests SET status='Expired' WHERE status IN ('Pending','Approved') AND ts<=?",(now()-86400,))
                output=dispatch(d,self.path,key[7:],x)
            self.send(200,json.dumps(output).encode())
        except (ValueError,sqlite3.IntegrityError,sqlite3.ProgrammingError,OverflowError) as e:
            self.send(400,json.dumps({'error':str(e) if isinstance(e,ValueError) else 'Check input or duplicate name'}).encode())

if __name__=='__main__':
    if '--clean' in sys.argv: DB=ROOT/'production-pilot.db'
    with closing(sqlite3.connect(DB)) as db: setup(db,'--clean' not in sys.argv)
    server=ThreadingHTTPServer(('127.0.0.1',8765),Handler)
    url='http://127.0.0.1:8765/#'+ADMIN
    print('Private group administrator link (keep secret):',url,flush=True)
    if '--no-browser' not in sys.argv:webbrowser.open(url)
    server.serve_forever()

