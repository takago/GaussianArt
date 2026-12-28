#!/usr/bin/env python3
"""Generate the offline sample collection; no dotenv, network or LLM access."""
import argparse
import hashlib
import json
from pathlib import Path
from gaussianart import __version__
from gaussianart.circle import STYLES, build_circle
from gaussianart.export import glb_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('output/samples'))
    args = parser.parse_args()
    # Do not overwrite existing collections (including the checked-in samples).
    args.output.mkdir(parents=True, exist_ok=False)
    specs = [(style, style, '南無阿弥陀仏', None) for style in STYLES]
    specs.append(('lab-logo', 'celestial', 'TAKAGO LABORATORY', '鷹合研究室'))
    manifest = {'generator': __version__, 'quality': 'standard', 'items': []}
    for name, style, text, center in specs:
        options = dict(center_text=center, quality='standard', seed=42, motion='animated')
        design, scene, _ = build_circle(style, text, **options)
        data = glb_bytes(scene)
        design_data = (json.dumps(design, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode('utf-8')
        files = {}
        for filename, content in [(name+'.glb',data),(name+'.design.json',design_data)]:
            (args.output/filename).write_bytes(content)
            files[filename] = {'bytes':len(content),'sha256':hashlib.sha256(content).hexdigest()}
        manifest['items'].append(dict(id=name, style=style, text=text, center_text=center, seed=42,
                                      gaussian_count=scene.count, duration=scene.duration, files=files))
        print(f'{name}: {scene.count} Gaussians, {len(data)} bytes')
    (args.output/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')


if __name__ == '__main__':
    main()
