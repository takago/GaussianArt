"""Independent, opt-in Generator API service. No catalogue imports or credentials."""
import argparse
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import hashlib
import hmac
import importlib.util
import logging
from pathlib import Path
import tempfile
import threading
import time
import uuid

from . import QUALITY, DesignError, write_spz
from .export import glb_bytes
from .planner import LLMConfig, OpenAIPlanner, PlannerError, plan_design
from .settings import read_settings, add_env_options

API = 'gaussiansplat.generator.v1'
MODELS = {'gaussianart-static': 'spz', 'gaussianart-animated': 'glb'}
TERMINAL = {'completed', 'failed', 'cancelled'}
MAX_BODY = 64 * 1024
MAX_PROMPT = 8 * 1024
MAX_RESULT = 16 * 1024**2
MAX_RETAINED_BYTES = 128 * 1024**2
MAX_PENDING = 16
MAX_JOBS = 100
LOG = logging.getLogger(__name__)

class Cancelled(Exception): pass
class JobDeadline(Exception): pass

@dataclass
class Job:
    id: str
    model: str
    prompt: str = field(repr=False)
    quality: str
    seed: int | None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    status: str = 'queued'
    phase: str = 'queued'
    error: str | None = None
    result: dict | None = None
    data: bytes | None = field(default=None, repr=False)
    finished: float | None = None

    def public(self):
        return {k: getattr(self, k) for k in ('id', 'model', 'status', 'phase', 'created_at', 'updated_at', 'error', 'result')}

class CheckedPlanner:
    def __init__(self, planner, check):
        self.planner, self.check, self.config = planner, check, planner.config
    @property
    def last_metrics(self):
        return getattr(self.planner, 'last_metrics', {})
    def complete(self, messages, **kwargs):
        self.check()
        if isinstance(self.planner, OpenAIPlanner):
            kwargs['check'] = self.check
        result = self.planner.complete(messages, **kwargs)
        self.check()
        return result

class Queue:
    def __init__(self, planner, models, ttl, timeout):
        self.planner, self.models, self.ttl, self.timeout = planner, models, ttl, timeout
        self.jobs = {}
        self.cv = threading.Condition()
        self.stopping = False
        self.active = None
        self.thread = None

    def expire(self):
        # Called under cv; an active cancelled job cannot be reused before worker exit.
        now = time.monotonic()
        for key, job in list(self.jobs.items()):
            if job is not self.active and job.finished is not None and now-job.finished >= self.ttl:
                del self.jobs[key]

    def terminal(self, job, status, error=None, result=None, data=None):
        job.status = job.phase = status
        job.error, job.result, job.data = error, result, data
        job.updated_at, job.finished = time.time(), time.monotonic()

    def start(self):
        self.thread = threading.Thread(target=self.run, name='gaussianart-worker', daemon=True)
        self.thread.start()

    def stop(self):
        with self.cv:
            self.stopping = True
            for j in self.jobs.values():
                if j.status not in TERMINAL: self.terminal(j, 'cancelled')
            self.cv.notify_all()
        self.thread.join(timeout=2)

    def run(self):
        while True:
            with self.cv:
                self.expire()
                if self.stopping: return
                job = next((j for j in self.jobs.values() if j.status == 'queued'), None)
                if job is None:
                    self.cv.wait(timeout=1)
                    continue
                self.active = job
                job.status, job.phase, job.updated_at = 'running', 'preparing', time.time()
            deadline = time.monotonic()+self.timeout
            def check():
                with self.cv:
                    if self.stopping or job.status == 'cancelled': raise Cancelled()
                    if time.monotonic() >= deadline: raise JobDeadline()
            def stage(phase):
                with self.cv:
                    check()
                    job.phase, job.updated_at = phase, time.time()
            try:
                stage('generating')
                fmt = MODELS[job.model]
                plan = plan_design(job.prompt, CheckedPlanner(self.planner, check), quality=job.quality,
                                   output_format=fmt, motion='static' if fmt=='spz' else 'animated', seed=job.seed)
                stage('encoding')
                if fmt == 'glb': data = glb_bytes(plan.scene)
                else:
                    with tempfile.TemporaryDirectory(prefix='gaussianart-job-') as tmp:
                        path = write_spz(plan.scene, Path(tmp)/'model.spz')
                        if path.stat().st_size > MAX_RESULT: raise DesignError('result size limit')
                        data = path.read_bytes()
                if not 0 < len(data) <= MAX_RESULT: raise DesignError('result size limit')
                result = {'kind':'object', 'format':fmt, 'gaussian_count':plan.scene.count,
                          'files':{'content':{'bytes':len(data), 'sha256':hashlib.sha256(data).hexdigest()}}}
                with self.cv:
                    check()
                    self.expire()
                    if sum(len(j.data) for j in self.jobs.values() if j.data is not None)+len(data)>MAX_RETAINED_BYTES:
                        self.terminal(job, 'failed', 'result_capacity')
                    else: self.terminal(job, 'completed', result=result, data=data)
            except Exception as e:
                # Never emit prompt, provider response, URL, credentials or raw exception in public state/log.
                code = ('timeout' if isinstance(e, (TimeoutError,JobDeadline)) else 'llm_failed' if isinstance(e, PlannerError)
                        else 'invalid_design_or_output' if isinstance(e, DesignError) else 'generation_failed')
                with self.cv:
                    if job.status not in TERMINAL:
                        if isinstance(e, Cancelled): self.terminal(job,'cancelled')
                        else:
                            self.terminal(job,'failed',code)
                            LOG.warning('job %s failed: %s',job.id,code)
            finally:
                with self.cv:
                    self.active = None
                    self.cv.notify_all()


def model_info(model):
    fmt=MODELS[model]
    result={'id':model,'kind':'object','input':'text','format':fmt,'mock':False,'noncommercial':False}
    if fmt=='spz': result['spz_version']=4
    return result


def create_app(*, token=None, planner=None, ttl=3600, timeout=1800, settings=None):
    """Factory; planner injection is for tests. No network request at startup."""
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import JSONResponse, Response
    # Avoid default 422 echo of untrusted form fields; manually validate bounded requests.
    if settings is None and (token is None or planner is None): settings=read_settings()
    token = settings.get('GS_GENERATOR_KEY','') if token is None else token
    if not 24 <= len(token) <= 512 or any(not 33<=ord(c)<=126 for c in token):
        raise ValueError('GS_GENERATOR_KEY must be 24..512 printable ASCII non-space characters')
    if not 1<=ttl<=86400 or not 1<=timeout<=7200: raise ValueError('invalid TTL or timeout')
    planner = OpenAIPlanner(LLMConfig.from_env(settings)) if planner is None else planner
    models = ['gaussianart-animated']
    if importlib.util.find_spec('spz') is not None: models.insert(0,'gaussianart-static')
    queue=Queue(planner, models, ttl, timeout)

    @asynccontextmanager
    async def lifespan(app):
        queue.start()
        try: yield
        finally: queue.stop()

    app=FastAPI(title='GaussianArt Generator API',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    # Pure ASGI middleware: bound and replay POST bytes without private Starlette APIs.
    from starlette.datastructures import Headers, MutableHeaders
    class Guard:
        def __init__(self, app): self.app=app
        async def __call__(self, scope, receive, send):
            if scope['type']!='http': return await self.app(scope,receive,send)
            headers=Headers(scope=scope)
            async def reject(code, message):
                return await JSONResponse({'detail':message},code,headers={'Cache-Control':'no-store'})(scope,receive,send)
            if not (scope['method']=='GET' and scope['path']=='/health'):
                supplied=headers.getlist('authorization')
                if len(supplied)!=1 or not hmac.compare_digest(supplied[0].encode('utf-8'), ('Bearer '+token).encode('ascii')):
                    return await reject(401,'Unauthorized')
            if scope['method']=='POST':
                lengths=headers.getlist('content-length')
                if len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit() or len(lengths[0])>10 or headers.get('transfer-encoding'):
                    return await reject(411,'Content-Length required')
                length=int(lengths[0])
                if length>MAX_BODY: return await reject(413,'Body too large')
                body=bytearray()
                while True:
                    message=await receive()
                    if message['type']=='http.disconnect': return
                    chunk=message.get('body',b'')
                    if len(body)+len(chunk)>MAX_BODY: return await reject(413,'Body too large')
                    body.extend(chunk)
                    if not message.get('more_body',False): break
                if len(body)!=length: return await reject(400,'Invalid body length')
                original=receive
                delivered=False
                async def replay():
                    nonlocal delivered
                    if delivered: return await original()
                    delivered=True
                    return {'type':'http.request','body':bytes(body),'more_body':False}
                receive=replay
            async def safe_send(message):
                if message['type']=='http.response.start':
                    h=MutableHeaders(scope=message)
                    h['Cache-Control']='no-store'; h['X-Content-Type-Options']='nosniff'
                await send(message)
            return await self.app(scope,receive,safe_send)
    app.add_middleware(Guard)

    def get(id):
        queue.expire()
        j=queue.jobs.get(str(id))
        if j is None: raise HTTPException(404,'Unknown or expired job')
        return j

    @app.get('/health')
    def health(): return {'status':'ok'}
    @app.get('/v1/info')
    def info(): return {'api':API,'result_ttl_seconds':ttl,'max_pending':MAX_PENDING,'models':[model_info(m) for m in models]}
    @app.get('/v1/models')
    def list_models(): return {'items':[model_info(m) for m in models]}
    @app.post('/v1/jobs',status_code=202)
    async def submit(request: Request):
        content_type=request.headers.get('content-type','').split(';',1)[0].strip().lower()
        if content_type not in ('multipart/form-data','application/x-www-form-urlencoded'):
            raise HTTPException(422,'Expected form fields')
        try:
            async with request.form(max_files=0,max_fields=5,max_part_size=MAX_BODY) as form:
                fields=list(form.multi_items())
        except Exception: raise HTTPException(422,'Invalid form') from None
        values=dict(fields)
        if len(fields)!=len(values) or not {'job_id','model','prompt'}<=values.keys() or set(values)-{'job_id','model','prompt','quality','seed'} or not all(isinstance(x,str) for x in values.values()):
            raise HTTPException(422,'Invalid job fields')
        try:
            id=str(uuid.UUID(values['job_id'])); model=values['model']; prompt=values['prompt']; quality=values.get('quality','standard')
            seed=values.get('seed')
            if seed is not None:
                if not seed.isascii() or not seed.isdigit() or len(seed)>19: raise ValueError()
                seed=int(seed)
            if model not in models or not prompt.strip() or len(prompt.encode('utf-8'))>MAX_PROMPT or quality not in QUALITY or (seed is not None and not 0<=seed<2**63): raise ValueError()
        except (ValueError,UnicodeError): raise HTTPException(422,'Invalid model, prompt, quality, seed or UUID') from None
        with queue.cv:
            queue.expire()
            old=queue.jobs.get(id)
            if old:
                if (old.model,old.prompt,old.quality,old.seed)!=(model,prompt,quality,seed): raise HTTPException(409,'Conflicting job ID')
                return old.public()
            if len(queue.jobs)>=MAX_JOBS or sum(j.status not in TERMINAL for j in queue.jobs.values())>=MAX_PENDING:
                raise HTTPException(429,'Generator capacity reached')
            j=Job(id,model,prompt,quality,seed); queue.jobs[id]=j; queue.cv.notify_all()
            return j.public()
    @app.get('/v1/jobs/{id}')
    def details(id: uuid.UUID):
        with queue.cv: return get(id).public()
    @app.post('/v1/jobs/{id}/cancel')
    def cancel(id: uuid.UUID):
        with queue.cv:
            j=get(id)
            if j.status not in TERMINAL: queue.terminal(j,'cancelled'); queue.cv.notify_all()
            return j.public()
    @app.get('/v1/jobs/{id}/result')
    def download(id: uuid.UUID):
        with queue.cv:
            j=get(id)
            if j.status!='completed': raise HTTPException(409,'Result not ready')
            data=j.data
        return Response(data,media_type='application/octet-stream')
    @app.get('/v1/jobs/{id}/thumbnail')
    @app.get('/v1/jobs/{id}/camera')
    def optional_asset(id: uuid.UUID):
        with queue.cv: get(id)
        raise HTTPException(404,'Asset unavailable')
    @app.delete('/v1/jobs/{id}')
    def delete(id: uuid.UUID):
        with queue.cv:
            j=get(id)
            if j.status not in TERMINAL or j is queue.active: raise HTTPException(409,'Job still active')
            del queue.jobs[j.id]
            return {'deleted':j.id}
    return app


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    add_env_options(p)
    p.add_argument('--host',default='127.0.0.1'); p.add_argument('--port',type=int,default=8103)
    p.add_argument('--ttl',type=int,default=3600); p.add_argument('--timeout',type=int,default=1800)
    args=p.parse_args(argv)
    try:
        import uvicorn
        app=create_app(ttl=args.ttl,timeout=args.timeout,settings=read_settings(env_file=args.env_file,no_env_file=args.no_env_file))
    except ImportError: p.error("Install service dependencies: pip install -e '.[service]'")
    except (ValueError,PlannerError) as e: p.error(str(e))
    uvicorn.run(app,host=args.host,port=args.port,access_log=False,ws="none")

if __name__=='__main__': main()
