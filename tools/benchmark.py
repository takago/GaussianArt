"""CPU-only synthetic benchmark; fresh process for each size, no rendering."""
import argparse
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
from time import perf_counter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gaussianart import compile_design
from gaussianart.export import glb_bytes

def one(n):
    d={'schema_version':1,'title':'Benchmark','duration':12,'layers':[{'id':'torus','geometry':{'type':'torus','radius':1,'tube_radius':.25,'count':n},'style':{'color':'#72CFFF','size':.006},'animation':[{'type':'spin','turns':1}]}]}
    a=[]; b=[]
    for _ in range(5):
        t=perf_counter(); scene=compile_design(d,'ultra'); a.append(perf_counter()-t)
        t=perf_counter(); raw=glb_bytes(scene); b.append(perf_counter()-t)
        assert scene.count==n
        size=len(raw); del raw,scene
    return dict(gaussian_count=n,compile_median_ms=round(statistics.median(a)*1000,3),glb_encode_median_ms=round(statistics.median(b)*1000,3),glb_bytes=size,process_peak_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--count',type=int,choices=(5000,20000,50000,100000));a=p.parse_args()
    if a.count: print(json.dumps(one(a.count)))
    else:
        print('Linux peak RSS includes Python, NumPy and jsonschema; 5 repeats, in-memory GLB only.')
        for n in (5000,20000,50000,100000):
            print(subprocess.check_output([sys.executable,__file__,'--count',str(n)],text=True).strip())
