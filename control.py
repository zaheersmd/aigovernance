"""Deployment policy layer. Caller owns a BEGIN IMMEDIATE transaction."""
import json
import re
import sqlite3
from dataclasses import dataclass
import server as core

@dataclass(frozen=True)
class Principal:
    user: str
    role: str
    company: int | None

READ = {'/state', '/history'}
MANAGE = {'/register','/pause','/rotate','/rule','/limits','/revoke','/simulate'}
RIGHTS = {'auditor': READ, 'reviewer': READ | {'/review'},
          'operator': READ | MANAGE, 'platform': READ | MANAGE | {'/company'}}

def principal(user, groups):
    # Only consume headers from the internal session verifier.
    if not re.fullmatch(r'[a-zA-Z0-9_@.+:-]{1,160}', user):
        raise PermissionError()
    roles = set()
    for group in groups.split(','):
        name = group.strip().removeprefix('/')
        if name == 'aegis-platform':
            roles.add(('platform', None))
        match = re.fullmatch(r'aegis-([1-9][0-9]{0,8})-(operator|reviewer|auditor)',name)
        if match:
            roles.add((match[2],int(match[1])))
    if len(roles) != 1:
        raise PermissionError()
    return Principal(user, *roles.pop())

def initialize(db):
    db.execute('PRAGMA journal_mode=WAL')
    if db.execute('PRAGMA user_version').fetchone()[0] not in (0,1):
        raise RuntimeError('Unsupported schema')
    if db.execute('PRAGMA user_version').fetchone()[0] == 0 and db.execute(
            "SELECT 1 FROM sqlite_master WHERE name='companies'").fetchone():
        raise RuntimeError('Use a new volume, not a demo database')
    core.setup(db,False)
    db.executescript("""
    BEGIN IMMEDIATE;
    CREATE TABLE IF NOT EXISTS limits_cfg(
        a INTEGER PRIMARY KEY, actions TEXT NOT NULL DEFAULT '[]',
        model TEXT NOT NULL DEFAULT '', quota INTEGER NOT NULL DEFAULT 100,
        expires INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS operations(
        a INTEGER NOT NULL, op TEXT NOT NULL, ts INTEGER NOT NULL,
        request TEXT UNIQUE, fingerprint TEXT NOT NULL, model TEXT NOT NULL,
        classification TEXT NOT NULL, PRIMARY KEY(a,op));
    CREATE INDEX IF NOT EXISTS daily ON operations(a,ts);
    CREATE INDEX IF NOT EXISTS status_ts ON requests(status,ts);
    CREATE INDEX IF NOT EXISTS evt_ts ON events(ts,id);
    CREATE UNIQUE INDEX IF NOT EXISTS agent_key ON agents(token) WHERE token IS NOT NULL;
    CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
      BEGIN SELECT RAISE(ABORT,'append only'); END;
    CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
      BEGIN SELECT RAISE(ABORT,'append only'); END;
    PRAGMA user_version=1;
    COMMIT;
    """)

def invalidate(db,a):
    db.execute("UPDATE requests SET status='Invalid' WHERE a=? AND status IN ('Approved','Pending')",(a,))

def checks(db, person, path, body):
    if path not in RIGHTS.get(person.role,set()):
        raise PermissionError()
    actor = person.role + ':' + person.user
    c, a = body.get('c'), body.get('a')
    tenant = person.company
    if tenant is not None and not db.execute('SELECT 1 FROM companies WHERE id=?',(tenant,)).fetchone():
        raise PermissionError()
    if path not in READ:
        if tenant is not None and (type(c) is not int or tenant != c):
            raise PermissionError()
        if path in {'/limits','/rotate','/revoke','/simulate'}:
            if type(a) is not int or type(c) is not int or not db.execute(
                    'SELECT 1 FROM agents WHERE id=? AND c=?',(a,c)).fetchone():
                raise PermissionError()
    if path=='/history':
        cursor=body.get('after',0)
        core.require(type(cursor) is int and cursor>=0)
        rows=db.execute("""SELECT * FROM events WHERE id>? AND (? IS NULL OR c=?)
                           ORDER BY id LIMIT 500""",(cursor,tenant,tenant))
        return {'events':[dict(row) for row in rows]}
    if path=='/limits':
        actions=body.get('actions')
        quota=body.get('quota')
        model=core.field(body,'model')
        core.require(type(actions) is list and all(type(s) is str and s in core.ACTIONS for s in actions),
                     'Invalid action grants')
        core.require(type(quota) is int and 1<=quota<=100000,'Invalid daily quota')
        core.require(re.fullmatch(r'[A-Za-z0-9./:_-]{1,80}',model),'Invalid model')
        actions=json.dumps(sorted(set(actions)))
        db.execute('UPDATE limits_cfg SET actions=?,quota=?,model=? WHERE a=?',(actions,quota,model,a))
        invalidate(db,a)
        core.event(db,c,a,'Agent permissions','Change',f'{model} / {quota} per day / {actions}',actor)
        return {}
    if path=='/revoke':
        db.execute('UPDATE agents SET token=NULL WHERE id=?',(a,))
        db.execute('UPDATE limits_cfg SET expires=0 WHERE a=?',(a,))
        invalidate(db,a)
        core.event(db,c,a,'Key revoked','Change','Gateway disabled',actor)
        return {}
    if path=='/review':
        core.require(core.field(body,'request').startswith('live_'),'Only live requests may be reviewed')
    if path=='/simulate':
        result=core.evaluate(db,c,a,core.field(body,'action'),core.field(body,'detail',240),actor+' (policy test)')
        if 'request' in result:
            db.execute("UPDATE requests SET status='Simulation' WHERE id=?",(result.pop('request'),))
        return result
    result=core.dispatch(db,path,'',body,(actor,tenant))
    if path=='/state':
        result['requests']=[r for r in result['requests'] if r['ts']+86400>core.now()]
        result.update(role=person.role,subject=person.user)
        limits={r['a']:dict(r) for r in db.execute("""SELECT l.* FROM limits_cfg l JOIN agents g ON l.a=g.id
            WHERE ? IS NULL OR g.c=?""",(tenant,tenant))}
        for item in result['agents']:
            cfg=limits[item['id']]
            cfg['actions']=json.loads(cfg['actions'])
            item['limits']=cfg
    elif path=='/register':
        db.execute('INSERT INTO limits_cfg(a) SELECT id FROM agents WHERE c=? AND name=?',(c,body['name'].strip()))
    elif path=='/company':
        db.execute("UPDATE rules SET mode='Block' WHERE c=?",(result['id'],))
        core.event(db,result['id'],None,'Default deny','Change','All actions blocked',actor)
    elif path=='/rotate':
        invalidate(db,a)
        db.execute('UPDATE limits_cfg SET expires=? WHERE a=?',(core.now()+30*86400,a))
    return result

def gateway(db,path,key,body):
    row=db.execute("""SELECT g.c,g.id,l.* FROM agents g JOIN limits_cfg l ON g.id=l.a
                      WHERE g.token=? AND l.expires>?""",(core.digest(key),core.now())).fetchone()
    if not row:
        raise PermissionError()
    a,c=row['id'],row['c']
    op=core.field(body,'operation')
    fingerprint=core.field(body,'fingerprint')
    core.require(re.fullmatch(r'[a-zA-Z0-9_-]{16,80}',op),'Invalid operation')
    core.require(re.fullmatch(r'[0-9a-f]{64}',fingerprint),'Invalid fingerprint')
    def block(reason):
        core.event(db,c,a,'Gateway denied','Block',op+' / '+reason,'Gateway')
        return {'decision':'Block','reason':reason}
    if path=='/redeem':
        request=core.field(body,'request')
        saved=db.execute('SELECT * FROM operations WHERE a=? AND op=? AND request=?',(a,op,request)).fetchone()
        if not saved or saved['fingerprint']!=fingerprint:
            return block('Operation mismatch')
        result=core.dispatch(db,path,key,body)
        if result['decision']=='Block':
            return block('Approval unavailable')
        return dict(result,operation=op,fingerprint=fingerprint)
    core.require(path=='/evaluate')
    action=core.field(body,'action')
    model=core.field(body,'model')
    classification=core.field(body,'classification')
    detail=core.field(body,'detail',120)
    if db.execute('SELECT 1 FROM operations WHERE a=? AND op=?',(a,op)).fetchone():
        return block('Duplicate operation')
    if action not in json.loads(row['actions']):
        return block('Action outside grant')
    if model!=row['model']:
        return block('Unapproved model')
    if classification not in ('public','internal'):
        return block('Data classification denied')
    start=core.now()//86400*86400
    if db.execute('SELECT count(*) FROM operations WHERE a=? AND ts>=?',(a,start)).fetchone()[0]>=row['quota']:
        return block('Daily quota reached')
    summary=f'{detail} | {model} | {classification} | {op} | {fingerprint}'
    result=core.evaluate(db,c,a,action,summary,'Gateway')
    db.execute('INSERT INTO operations VALUES(?,?,?,?,?,?,?)',
               (a,op,core.now(),result.get('request'),fingerprint,model,classification))
    return dict(result,operation=op,fingerprint=fingerprint)

