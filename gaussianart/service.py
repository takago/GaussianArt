"""Independent, opt-in Generation Service. No catalogue imports or credentials."""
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
from .circle import STYLES, build_circle
from .text import validate_text
from .settings import read_settings, add_env_options

API = 'gaussiansplat.generator.v1'
MODELS = {'gaussianart-static': 'spz', 'gaussianart-animated': 'glb',
          'gaussianart-circle-static': 'spz', 'gaussianart-circle-animated': 'glb'}
CIRCLE_MODELS = frozenset(('gaussianart-circle-static', 'gaussianart-circle-animated'))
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
    prompt: str | None = field(repr=False)
    quality: str
    seed: int | None
    style: str | None = None
    text: str | None = field(default=None, repr=False)
    center_text: str | None = field(default=None, repr=False)
    repeat: int | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    status: str = 'queued'
    phase: str = 'queued'
    error: str | None = None
    result: dict | None = None
    data: bytes | None = field(default=None, repr=False)
    finished: float | None = None
    idempotency_key: str | None = field(default=None, repr=False)

    def parameters(self):
        return (self.model,self.prompt,self.quality,self.seed,
                self.style,self.text,self.center_text,self.repeat)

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
                motion = 'static' if fmt=='spz' else 'animated'
                planner = self.planner if job.prompt is not None else None
                if planner is not None:
                    planner = CheckedPlanner(planner, check)
                if job.model in CIRCLE_MODELS:
                    _, scene, _ = build_circle(job.style,job.text,planner=planner,prompt=job.prompt,check=check,
                        quality=job.quality,seed=job.seed,center_text=job.center_text,repeat=job.repeat,motion=motion)
                else:
                    scene = plan_design(job.prompt, planner, quality=job.quality,
                                        output_format=fmt, motion=motion, seed=job.seed).scene
                stage('encoding')
                if fmt == 'glb': data = glb_bytes(scene)
                else:
                    with tempfile.TemporaryDirectory(prefix='gaussianart-job-') as tmp:
                        path = write_spz(scene, Path(tmp)/'model.spz')
                        if path.stat().st_size > MAX_RESULT: raise DesignError('result size limit')
                        data = path.read_bytes()
                if not 0 < len(data) <= MAX_RESULT: raise DesignError('result size limit')
                result = {'kind':'object', 'format':fmt, 'gaussian_count':scene.count,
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


def model_info(model, llm_available):
    fmt=MODELS[model]
    circle=model in CIRCLE_MODELS
    result={'id':model,'kind':'object','input':'text','format':fmt,'mock':False,'noncommercial':False}
    if fmt=='spz': result['spz_version']=4
    # Optional additive discovery metadata. No provider identity or connection data.
    params = {'quality':{'type':'string','enum':list(QUALITY),'default':'high' if circle else 'standard'},
              'seed':{'type':'integer','minimum':0,'maximum':2**63-1}}
    if circle:
        params['seed']['default']=42
        params.update(style={'type':'string','enum':list(STYLES),'default':'lotus'},
                      text={'type':'string','required':True,'minLength':1,'maxLength':64},
                      center_text={'type':'string','minLength':1,'maxLength':64},
                      repeat={'type':'integer','minimum':1,'maximum':64})
    if llm_available:
        params['prompt']={'type':'string','required':not circle,'maxBytes':MAX_PROMPT}
    result['parameters']=params
    return result


def _decimal(value, maximum, minimum=0):
    if not value.isascii() or not value.isdigit() or len(value)>19: raise ValueError()
    n=int(value)
    if not minimum<=n<=maximum: raise ValueError()
    return n


def _job(values, models, llm_available):
    model=values['model']
    if model not in models: raise ValueError()
    circle=model in CIRCLE_MODELS
    allowed={'model','prompt','quality','seed'}
    if circle: allowed |= {'style','text','center_text','repeat'}
    if set(values)-allowed: raise ValueError()
    prompt=values.get('prompt')
    if circle and prompt=='': prompt=None
    if prompt is None:
        if not circle: raise ValueError()
    elif not llm_available or not prompt.strip() or len(prompt.encode('utf-8'))>MAX_PROMPT: raise ValueError()
    quality=values.get('quality','high' if circle else 'standard')
    if quality not in QUALITY: raise ValueError()
    seed=_decimal(values['seed'],2**63-1) if 'seed' in values else (42 if circle else None)
    job=Job(str(uuid.uuid4()),model,prompt,quality,seed)
    if circle:
        job.style=values.get('style','lotus'); job.text=values['text']; job.center_text=values.get('center_text') or None
        if job.style not in STYLES: raise ValueError()
        for value in (job.text,job.center_text):
            if value is None: continue
            if not 1<=len(value)<=64: raise ValueError()
            validate_text({'text':value,'layout':'circular','radius':1})
        if 'repeat' in values: job.repeat=_decimal(values['repeat'],64,1)
    return job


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
    if planner is None and (settings.get('GS_ART_LLM_BASE_URL') or settings.get('GS_ART_LLM_MODEL')):
        planner = OpenAIPlanner(LLMConfig.from_env(settings))
    models = [m for m,fmt in MODELS.items() if (planner is not None or m in CIRCLE_MODELS)
              and (fmt!='spz' or importlib.util.find_spec('spz') is not None)]
    queue=Queue(planner, models, ttl, timeout)

    @asynccontextmanager
    async def lifespan(app):
        queue.start()
        try: yield
        finally: queue.stop()

    app=FastAPI(title='GaussianArt Generation API',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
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
    def info(): return {'api':API,'job_id_policy':'server','result_ttl_seconds':ttl,'max_pending':MAX_PENDING,'models':[model_info(m, planner is not None) for m in models]}
    @app.get('/v1/models')
    def list_models(): return {'items':[model_info(m, planner is not None) for m in models]}
    @app.post('/v1/jobs',status_code=202)
    async def submit(request: Request):
        keys=request.headers.getlist('idempotency-key')
        if len(keys)>1 or (keys and not (1<=len(keys[0])<=128 and all(33<=ord(c)<=126 and c!=',' for c in keys[0]))):
            raise HTTPException(422,'Invalid Idempotency-Key')
        key=keys[0] if keys else None
        content_type=request.headers.get('content-type','').split(';',1)[0].strip().lower()
        if content_type not in ('multipart/form-data','application/x-www-form-urlencoded'):
            raise HTTPException(422,'Expected form fields')
        try:
            async with request.form(max_files=0,max_fields=10,max_part_size=MAX_BODY) as form:
                fields=list(form.multi_items())
        except Exception: raise HTTPException(422,'Invalid form') from None
        values=dict(fields)
        if len(fields)!=len(values) or 'model' not in values or not all(isinstance(x,str) for x in values.values()):
            raise HTTPException(422,'Invalid job fields')
        try: j=_job(values,models,planner is not None)
        except (KeyError,ValueError,UnicodeError,DesignError):
            raise HTTPException(422,'Invalid job parameters') from None
        with queue.cv:
            queue.expire()
            if key is not None:
                old=next((job for job in queue.jobs.values() if job.idempotency_key==key),None)
                if old is not None:
                    if old.parameters()!=j.parameters(): raise HTTPException(409,'Conflicting Idempotency-Key')
                    return old.public()
            if len(queue.jobs)>=MAX_JOBS or sum(j.status not in TERMINAL for j in queue.jobs.values())>=MAX_PENDING:
                raise HTTPException(429,'Generator capacity reached')
            while j.id in queue.jobs:
                j.id=str(uuid.uuid4())
            j.idempotency_key=key
            queue.jobs[j.id]=j; queue.cv.notify_all()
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
