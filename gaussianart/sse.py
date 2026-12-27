"""Bounded OpenAI-compatible SSE reader; reasoning text is never retained or displayed."""
import json
from time import perf_counter

MAX_WIRE = 16 * 1024 * 1024
MAX_EVENT = 1024 * 1024


def usage_metrics(obj, metrics):
    usage = obj.get('usage')
    if isinstance(usage, dict):
        for name in ('prompt_tokens', 'completion_tokens', 'total_tokens'):
            value = usage.get(name)
            if type(value) is int and 0 <= value <= 2**53-1:
                metrics[name] = value


def read_completion(res, *, start, metrics, check=None, progress=None):
    from .planner import PlannerError, TruncatedResponse, MAX_RESPONSE
    def elapsed():
        return round(perf_counter()-start, 6)
    if res.headers.get_content_type() != 'text/event-stream':
        raise PlannerError('LLM streaming requires text/event-stream; disable stream for incompatible gateways')
    data=[]; event_size=wire=content_bytes=0
    pieces=[]; stopped=False; last_progress=0.
    metrics.update(sse_events=0, content_bytes=0, first_delta_seconds=None, ttft_seconds=None)
    while True:
        if check is not None: check()
        line=res.readline(min(MAX_EVENT+1, MAX_WIRE-wire+1))
        if check is not None: check()
        if not line:
            raise PlannerError('LLM stream ended before [DONE]; incomplete response discarded')
        wire+=len(line)
        if wire>MAX_WIRE or len(line)>MAX_EVENT:
            raise PlannerError('LLM SSE response exceeds wire or event limit')
        if not line.endswith(b'\n'):
            raise PlannerError('LLM stream ended with incomplete SSE line')
        line=line.rstrip(b'\r\n')
        if line:
            if line.startswith(b':'): continue
            name, sep, value=line.partition(b':')
            if name==b'data':
                if value.startswith(b' '): value=value[1:]
                event_size+=len(value)+1
                if event_size>MAX_EVENT: raise PlannerError('LLM SSE event exceeds 1 MiB')
                data.append(value)
            continue
        if not data: continue
        raw=b'\n'.join(data); data=[]; event_size=0
        if raw==b'[DONE]':
            if not stopped or not pieces or not ''.join(pieces).strip():
                raise PlannerError('LLM stream ended without a complete design response')
            seconds=perf_counter()-start
            first=metrics['first_delta_seconds']
            if first is not None and 'completion_tokens' in metrics and seconds>first:
                metrics['completion_tokens_per_second_estimate']=round(metrics['completion_tokens']/(seconds-first),3)
            if progress is not None: progress(metrics,seconds)
            return ''.join(pieces)
        try:
            obj=json.loads(raw.decode('utf-8'))
            if not isinstance(obj,dict): raise ValueError()
            if obj.get('error'): raise PlannerError('LLM returned a streaming error')
            choices=obj['choices']
            if not isinstance(choices,list) or len(choices)>1: raise ValueError()
            usage_metrics(obj, metrics)
            metrics['sse_events']+=1
            if not choices: continue
            choice=choices[0]
            if not isinstance(choice,dict) or choice.get('index',0)!=0: raise ValueError()
            delta=choice.get('delta',{})
            if not isinstance(delta,dict): raise ValueError()
            if delta.get('refusal'): raise PlannerError('LLM refused to generate a design')
            if delta.get('tool_calls') or delta.get('function_call'):
                raise PlannerError('LLM did not return a normal design response')
            content=delta.get('content')
            if content is not None and not isinstance(content,str): raise ValueError()
            reason=delta.get('reasoning_content') or delta.get('reasoning')
            finish=choice.get('finish_reason')
            if stopped and (content or reason or finish is not None): raise ValueError()
            first=False
            if (content or isinstance(reason,str) and reason) and metrics['first_delta_seconds'] is None:
                metrics['first_delta_seconds']=elapsed(); first=True
            if content:
                content_bytes+=len(content.encode('utf-8'))
                if content_bytes>MAX_RESPONSE: raise PlannerError('LLM response exceeds 1 MiB')
                pieces.append(content); metrics['content_bytes']=content_bytes
                if metrics['ttft_seconds'] is None: metrics['ttft_seconds']=elapsed(); first=True
            if progress is not None and (first or elapsed()-last_progress>=2):
                last_progress=elapsed(); progress(metrics,last_progress)
            if finish=='length': raise TruncatedResponse('LLM output truncated; increase token limit or simplify prompt')
            if finish=='stop': stopped=True
            elif finish is not None: raise PlannerError('LLM did not return a normal design response')
        except (ValueError,KeyError,TypeError,UnicodeError,RecursionError,AttributeError):
            raise PlannerError('invalid OpenAI-compatible SSE response') from None
