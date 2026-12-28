"""Generate local Gaussian art from JSON or an OpenAI-compatible LLM."""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from . import __version__, QUALITY, compile_design, load_design, write_glb, write_spz, DesignError
from .planner import LLMConfig, OpenAIPlanner, plan_design, MAX_PROMPT
from .settings import read_settings, add_env_options


def _prompt(args):
    if args.prompt_file is None: return args.prompt
    with args.prompt_file.open('rb') as f: raw=f.read(MAX_PROMPT+1)
    if len(raw)>MAX_PROMPT: raise DesignError('prompt exceeds 16 KiB')
    return raw.decode('utf-8')


def _export(scene,path):
    if path.suffix.lower()=='.glb': write_glb(scene,path)
    elif path.suffix.lower()=='.spz': write_spz(scene,path)
    else: raise DesignError('output must be .spz or .glb')


def _check_outputs(paths,inputs,force):
    resolved=[p.resolve() for p in paths]
    if len(set(resolved))!=len(resolved) or set(resolved)&{p.resolve() for p in inputs if p is not None}:
        raise DesignError('output must not replace input or another output')
    for p in paths:
        if p.is_symlink() or (p.exists() and (not force or not p.is_file())):
            raise DesignError('output already exists or is not a regular file; use --force or GS_ART_OVERWRITE=1 only for regular files')


def _stats(scene,quality):
    return {'title':scene.title,'gaussian_count':scene.count,'nodes':len(scene.nodes),'duration':scene.duration,'animated':scene.animated,'quality':quality}


def _publish_design(args, scene, design, report):
    output=args.output
    design_path=output.with_suffix(output.suffix+'.design.json'); report_path=output.with_suffix(output.suffix+'.report.json')
    destinations=[output,design_path,report_path]
    inputs=[getattr(args,'design',None),getattr(args,'prompt_file',None),args.env_file or (None if args.no_env_file else Path('.env'))]
    _check_outputs(destinations,inputs,args.force)
    report.update(output=str(output),design=str(design_path))
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.gaussianart-',dir=output.parent) as directory:
        temp=Path(directory); staged=[temp/p.name for p in destinations]
        start=perf_counter(); _export(scene,staged[0]); report.update(bytes=staged[0].stat().st_size,export_seconds=round(perf_counter()-start,6))
        staged[1].write_text(json.dumps(design,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        staged[2].write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        _check_outputs(destinations,inputs,args.force)
        published=[]
        try:
            for src,dst in zip(staged,destinations):
                if args.force: os.replace(src,dst)
                else: os.link(src,dst)
                published.append(dst)
        except OSError:
            if not args.force:
                for src,dst in zip(staged,published):
                    if dst.exists() and os.path.samestat(src.stat(),dst.stat()): dst.unlink()
            raise
    return report

def _llm_generate(args):
    output=args.output; ext=output.suffix.lower()
    if ext not in ('.glb','.spz'): raise DesignError('output must be .spz or .glb')
    design_path=output.with_suffix(output.suffix+'.design.json'); report_path=output.with_suffix(output.suffix+'.report.json')
    destinations=[output,design_path,report_path]
    _check_outputs(destinations,[args.design,args.prompt_file],args.force)
    prompt=_prompt(args); previous=load_design(args.design) if args.command=='revise' else None
    planner=OpenAIPlanner(LLMConfig.from_env(args.settings)); config=planner.config
    result=plan_design(prompt,planner,quality=args.quality,output_format=ext[1:],previous=previous,motion=args.motion)
    report=_stats(result.scene,args.quality)
    report.update(model=config.model,response_mode=config.response_mode,reasoning_effort=config.reasoning_effort,attempts=result.attempts,planning_mode=result.planning_mode,
                  stream=config.stream,diagnostics=list(result.diagnostics),
                  llm_seconds=round(result.llm_seconds,6),validation_seconds=round(result.validation_seconds,6),
                  operation=args.command,output=str(output),design=str(design_path),prompt=prompt)
    return _publish_design(args,result.scene,result.design,report)


def _circle_generate(args):
    from .circle import build_circle
    ext=args.output.suffix.lower()
    if ext not in ('.glb','.spz'): raise DesignError('output must be .spz or .glb')
    if ext=='.spz' and args.motion!='static': raise DesignError('SPZ cannot store animation; use --motion static')
    _check_outputs([args.output,args.output.with_suffix(args.output.suffix+'.design.json'),args.output.with_suffix(args.output.suffix+'.report.json')],
                   [args.env_file or (None if args.no_env_file else Path('.env'))],args.force)
    planner = (OpenAIPlanner(LLMConfig.from_env(args.settings))
               if args.prompt is not None else None)
    design, scene, metrics = build_circle(args.style,args.text,planner=planner,prompt=args.prompt,
        center_text=args.center_text,quality=args.quality,seed=args.seed,repeat=args.repeat,motion=args.motion)
    report={'operation':'circle','style':args.style,'text':args.text,'center_text':args.center_text,**metrics}
    report.update(_stats(scene,args.quality))
    return _publish_design(args,scene,design,report)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--version',action='version',version=__version__)
    add_env_options(p)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('validate','generate','revise'):
        s=sub.add_parser(name); s.add_argument('--quality',choices=QUALITY,default='standard')
        if name=='validate': s.add_argument('--design',type=Path,required=True); continue
        add_env_options(s,suppress_defaults=True)
        s.add_argument('--output',type=Path,required=True)
        overwrite=s.add_mutually_exclusive_group()
        overwrite.add_argument('--force',action='store_true',default=None,help='replace existing regular output files')
        overwrite.add_argument('--no-overwrite',dest='force',action='store_false',help='protect existing outputs even if GS_ART_OVERWRITE=1')
        s.add_argument('--motion',choices=('auto','static','animated'),default='auto',help='LLM output motion constraint')
        group=s.add_mutually_exclusive_group(required=True)
        if name=='generate': group.add_argument('--design',type=Path)
        else: s.add_argument('--design',type=Path,required=True)
        group.add_argument('--prompt'); group.add_argument('--prompt-file',type=Path)
    from .circle import STYLES
    c=sub.add_parser('circle',help='generate a parametric magic circle (LLM optional)')
    add_env_options(c,suppress_defaults=True)
    c.add_argument('--style',choices=STYLES,default='lotus')
    c.add_argument('--text',required=True)
    c.add_argument('--center-text')
    c.add_argument('--repeat',type=int,help='phrase repetitions; default automatically fits the ring')
    c.add_argument('--seed',type=int,default=42)
    c.add_argument('--prompt',help='optional LLM palette and motion direction')
    c.add_argument('--quality',choices=QUALITY,default='high')
    c.add_argument('--motion',choices=('static','animated'),default='animated')
    c.add_argument('--output',type=Path,required=True)
    overwrite=c.add_mutually_exclusive_group()
    overwrite.add_argument('--force',action='store_true',default=None)
    overwrite.add_argument('--no-overwrite',dest='force',action='store_false')
    sub.add_parser('schema')
    sub.add_parser('fonts',help='check installed font aliases')
    args=p.parse_args(argv)
    if args.env_file is not None and args.no_env_file: p.error('--env-file and --no-env-file are mutually exclusive')
    if args.command=='fonts':
        from .text import font_status
        print(json.dumps(font_status(),indent=2)); return 0
    if args.command=='schema':
        from .schema import SCHEMA
        print(json.dumps(SCHEMA,ensure_ascii=False,indent=2)); return 0
    try:
        if args.command in ('generate','revise','circle'):
            args.settings=read_settings(env_file=args.env_file,no_env_file=args.no_env_file)
            if args.force is None:
                value=args.settings.get('GS_ART_OVERWRITE','1').strip().lower()
                if value not in ('0','1','true','false','yes','no','on','off'):
                    raise DesignError('GS_ART_OVERWRITE must be 0 or 1 (or a boolean)')
                args.force=value in ('1','true','yes','on')
        if args.command=='circle':
            report=_circle_generate(args)
        elif args.command!='validate' and (args.prompt is not None or args.prompt_file is not None):
            report=_llm_generate(args)
        else:
            if args.command=='generate' and args.motion!='auto': raise DesignError('--motion is for LLM generation; edit the input design instead')
            start=perf_counter(); scene=compile_design(load_design(args.design),args.quality); seconds=perf_counter()-start
            report=_stats(scene,args.quality); report['compile_seconds']=round(seconds,6)
            if args.command=='generate':
                _check_outputs([args.output],[args.design],args.force)
                start=perf_counter()
                args.output.parent.mkdir(parents=True,exist_ok=True)
                with tempfile.TemporaryDirectory(prefix='.gaussianart-',dir=args.output.parent) as directory:
                    staged=Path(directory)/args.output.name
                    _export(scene,staged)
                    _check_outputs([args.output],[args.design],args.force)
                    if args.force: os.replace(staged,args.output)
                    else: os.link(staged,args.output)
                report.update(output=str(args.output),bytes=args.output.stat().st_size,export_seconds=round(perf_counter()-start,6))
        print(json.dumps(report,ensure_ascii=False,indent=2)); return 0
    except (ValueError,OSError,RuntimeError,AttributeError) as e:
        print('GaussianArt: '+str(e)[:300],file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
