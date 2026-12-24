"""Copy a GLB with skinned meshes promoted from identity scene containers.

Node indices, skin joints, animation channels and the binary chunk are retained.
The default mode only checks the hierarchy. Output must be a new file.
"""
import argparse
import json
from pathlib import Path
import shutil
import struct

parser = argparse.ArgumentParser()
parser.add_argument('--source', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--execute', action='store_true')
args = parser.parse_args()
if not args.source.is_file() or args.output.exists():
    raise SystemExit('Missing source or output already exists')
with args.source.open('rb') as source:
    magic, version, total, size, kind = struct.unpack('<4sIII4s', source.read(20))
    if (magic, version, kind) != (b'glTF', 2, b'JSON'):
        raise SystemExit('Expected GLB 2.0 JSON chunk')
    data = json.loads(source.read(size))
    chunk_size, chunk_kind = struct.unpack('<I4s', source.read(8))
    if chunk_kind != b'BIN\0' or source.tell() + chunk_size != total:
        raise SystemExit('Expected one binary chunk')
    if len(data['scenes']) != 1:
        raise SystemExit('Expected one scene')
    nodes = data['nodes']; roots = data['scenes'][0]['nodes']; moved = 0
    for parent in list(roots):
        node = nodes[parent]
        for child in list(node.get('children', [])):
            if 'skin' not in nodes[child]:
                continue
            if set(node) & {'matrix', 'rotation', 'translation', 'scale'}:
                raise SystemExit('Parent has a transform')
            node['children'].remove(child); roots.append(child); moved += 1
        if not node.get('children'):
            node.pop('children', None)
    if any(i not in roots for i, node in enumerate(nodes) if 'skin' in node):
        raise SystemExit('A skinned mesh has a non-root ancestor')
    print('GLB_SKIN_ROOT_PLAN', json.dumps({'promoted': moved, 'output': str(args.output)}))
    if not args.execute:
        raise SystemExit(0)
    raw = json.dumps(data, separators=(',', ':')).encode()
    raw += b' ' * (-len(raw) % 4)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as dest:
        dest.write(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(raw) + chunk_size, len(raw), b'JSON'))
        dest.write(raw)
        dest.write(struct.pack('<I4s', chunk_size, b'BIN\0'))
        shutil.copyfileobj(source, dest, length=1024 * 1024)
