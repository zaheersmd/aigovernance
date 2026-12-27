"""ASGI entry point for the isolated deployment. Never serve the demo HTTP handler."""
from contextlib import asynccontextmanager, closing
import json
import logging
import os
import sqlite3
from pathlib import Path
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST
import control
import server as core

LOG=logging.getLogger('uvicorn.error')
DECISIONS=Counter('aegis_decisions','Runtime decisions',['decision'])
FAILURES=Counter('aegis_failures','Rejected API requests',['status'])
ROOT=Path(__file__).parent
MACHINE={'/evaluate','/redeem'}
PATHS=set.union(*control.RIGHTS.values()) | MACHINE

def connect(path):
    db=sqlite3.connect(path,timeout=5)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA synchronous=FULL')
    return db

def session(cookie):
    if not cookie:
        raise PermissionError()
    with httpx.Client(timeout=4,trust_env=False,follow_redirects=False) as client:
        r=client.get('http://identity:4180/oauth2/auth',headers={'Cookie':cookie})
    if r.status_code!=202:
        raise PermissionError()
    return control.principal(r.headers.get('X-Auth-Request-User',''),r.headers.get('X-Auth-Request-Groups',''))

def transact(path,dbfile,user,key,body):
    with closing(connect(dbfile)) as db, db:
        if path in control.READ:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
        else:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""UPDATE requests SET status='Expired' WHERE status IN ('Pending','Approved')
                          AND ts<=?""",(core.now()-86400,))
        if path in MACHINE:
            return control.gateway(db,path,key,body)
        return control.checks(db,user,path,body)

def create_app(dbfile=None,origin=None,verify=session):
    @asynccontextmanager
    async def lifespan(app):
        url=origin or os.environ['AEGIS_ORIGIN']
        if not url.startswith('https://') or '/' in url[8:] or len(url)<9:
            raise RuntimeError('Set AEGIS_ORIGIN to the public HTTPS origin without trailing slash')
        app.state.origin=url
        app.state.path=dbfile or '/data/control.db'
        with closing(connect(app.state.path)) as db:
            control.initialize(db)
        yield

    app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    def fail(code,message):
        FAILURES.labels(str(code)).inc()
        return JSONResponse({'error':message},status_code=code)

    @app.middleware('http')
    async def headers(request,call_next):
        res=await call_next(request)
        res.headers['Cache-Control']='no-store'
        res.headers['Content-Security-Policy']="default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
        res.headers['Referrer-Policy']='no-referrer'
        res.headers['X-Content-Type-Options']='nosniff'
        return res

    @app.get('/ready')
    def ready():
        with closing(connect(app.state.path)) as db:
            db.execute('SELECT id FROM events LIMIT 1').fetchone()
        return {'ready':True}

    @app.get('/metrics')
    def metrics():
        return Response(generate_latest(),headers={'Content-Type':CONTENT_TYPE_LATEST})

    @app.get('/')
    def index(request: Request):
        try:
            verify(request.headers.get('cookie',''))
        except PermissionError:
            if '_oauth2_proxy=' in request.headers.get('cookie',''):
                return Response('Session expired or missing Aegis role. Sign out at /oauth2/sign_out and retry.',403)
            return RedirectResponse('/oauth2/start?rd=/')
        except httpx.HTTPError:
            return fail(503,'Session provider unavailable')
        return Response((ROOT/'index.html').read_text(encoding='utf8').replace('<html lang="en">','<html lang="en" data-sso="true">'),media_type='text/html')

    @app.get('/{asset}')
    def assets(asset:str):
        if asset not in ('style.css','app.js'):
            return fail(404,'Unknown resource')
        return FileResponse(ROOT/asset,media_type='text/javascript' if asset=='app.js' else 'text/css')

    @app.post('/{operation}')
    async def execute(operation:str,request:Request):
        path='/'+operation
        if path not in PATHS:
            return fail(404,'Unknown operation')
        if request.headers.get('content-type','').split(';')[0].lower()!='application/json':
            return fail(415,'JSON required')
        try:
            key=''
            user=None
            if path in MACHINE:
                auth=request.headers.get('authorization','')
                if not auth.startswith('Bearer ') or len(auth)!=50:
                    raise PermissionError()
                key=auth[7:]
            else:
                if request.headers.get('origin')!=app.state.origin or request.headers.get('x-aegis')!='console':
                    raise PermissionError()
                user=await run_in_threadpool(verify,request.headers.get('cookie',''))
            raw=bytearray()
            async for chunk in request.stream():
                if len(raw)+len(chunk)>8192:
                    return fail(413,'Request too large')
                raw.extend(chunk)
            body=json.loads(raw)
            if not isinstance(body,dict):
                return fail(400,'Expected an object')
            result=await run_in_threadpool(transact,path,app.state.path,user,key,body)
            if path in MACHINE:
                DECISIONS.labels(result['decision']).inc()
            return JSONResponse(result)
        except PermissionError:
            LOG.warning('Unauthorized request to %s',path)
            return fail(403,'Access denied. Check your role or sign in again.')
        except (ValueError,OverflowError,sqlite3.ProgrammingError,RecursionError):
            return fail(400,'Invalid request or unavailable resource')
        except sqlite3.IntegrityError:
            return fail(409,'Record conflict')
        except (sqlite3.Error,httpx.HTTPError):
            LOG.error('Dependency failure at %s',path)
            return fail(503,'Service unavailable')
    return app

app=create_app()

