"""Read-only comparison of Core face morph names and displacement statistics."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys

import bpy
import numpy as np

parser = argparse.ArgumentParser()
for name in ('core', 'pmx', 'parser'):
    parser.add_argument('--' + name, type=Path, required=True)
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
if not all(p.is_file() for p in (args.core, args.pmx, args.parser)):
    raise SystemExit('Missing input')
spec = importlib.util.spec_from_file_location('pmx', str(args.parser.resolve()))
pmx = importlib.util.module_from_spec(spec); spec.loader.exec_module(pmx)
model = pmx.load(str(args.pmx.resolve()))
bpy.ops.wm.open_mainfile(filepath=str(args.core.resolve()))
keys = bpy.data.objects['Module_Face_Expressions'].data.shape_keys.key_blocks
def coords(key):
    values = np.empty(len(key.data) * 3, np.float32)
    key.data.foreach_get('co', values)
    return values.reshape(-1, 3)
basis = coords(keys['Basis'])
core = {}
for key in keys:
    if key.name == 'Basis':
        continue
    lengths = np.linalg.norm(coords(key) - basis, axis=1)
    changed = lengths[lengths > 1e-6]
    core[key.name] = (len(changed), float(changed.max(initial=0)),
                      float(changed.mean()) if len(changed) else 0.)
mmd = {}
for morph in model.morphs:
    lengths = np.array([np.linalg.norm(off.offset) * .1 for off in morph.offsets])
    mmd[morph.name_e.replace(' ', '_')] = (len(lengths), float(lengths.max(initial=0)),
                                           float(lengths.mean()) if len(lengths) else 0.)
names_equal = core.keys() == mmd.keys()
counts_equal = names_equal and all(core[n][0] == mmd[n][0] for n in core)
delta = max((abs(core[n][1] - mmd[n][1]) for n in core.keys() & mmd.keys()), default=0.)
report = {'core_count': len(core), 'pmx_count': len(mmd), 'names_equal': names_equal,
          'changed_vertex_counts_equal': counts_equal, 'maximum_delta_difference_m': delta,
          'scope': 'names, changed vertex counts and displacement magnitudes'}
print('CORE_EXPRESSION_PARITY', json.dumps(report))
if not counts_equal or delta > 1e-5:
    raise SystemExit(1)
