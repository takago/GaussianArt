"""Run the *actual* pinned GaussianSplat-Server validator on generated assets."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--server-root',required=True,type=Path);p.add_argument('assets',nargs='+',type=Path);a=p.parse_args()
    root=a.server_root.resolve()
    def git(*args): return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
    if git('rev-parse','HEAD')!=git('rev-parse','v0.2.0-preview1^{commit}') or git('status','--porcelain','--untracked-files=no'):
        p.error('Use a clean Server checkout at v0.2.0-preview1')
    sys.path.insert(0,str(root))
    from server.formats import inspect_glb,inspect_spz
    for asset in a.assets:
        if asset.suffix.lower()=='.glb': result=inspect_glb(asset)
        elif asset.suffix.lower()=='.spz': result=inspect_spz(asset)
        else: p.error(f'Unsupported asset: {asset}')
        print(json.dumps({'file':str(asset),**result},ensure_ascii=False))
if __name__=='__main__': main()
