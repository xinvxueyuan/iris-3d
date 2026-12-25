"""Coordinate conversion and strict matching for the experimental eye patch."""
from collections import defaultdict
from itertools import product

import numpy as np


def gltf(v):
    return np.asarray(v)[..., [0, 2, 1]] * np.array([1, 1, -1], np.float32)


def blender_from_gltf(v):
    return np.asarray(v)[..., [0, 2, 1]] * np.array([1, -1, 1], np.float32)


def load_patch(path):
    with np.load(path, allow_pickle=False) as f:
        data = {k: f[k] for k in f.files}
    if data['corrections'].shape != (len(data['key_names'])+1, len(data['source_positions']), 3):
        raise ValueError('Invalid correction dimensions')
    if not all(np.isfinite(data[k]).all() for k in ('source_positions', 'corrections', 'vertices', 'morphs', 'normals')):
        raise ValueError('Non-finite patch')
    return data


class SourceLookup:
    def __init__(self, patch):
        self.positions = patch['source_positions']
        self.names = patch['source_materials']
        self.corrections = patch['corrections']
        self.buckets = defaultdict(list)
        for i, (name, pos) in enumerate(zip(patch['source_materials'], self.positions)):
            self.buckets[(str(name), *np.round(pos*100000).astype(int))].append(i)

    def match(self, material, position):
        cell = np.round(position*100000).astype(int)
        candidates = []
        for offset in product((-1, 0, 1), repeat=3):
            candidates.extend(self.buckets.get((material, *(cell+offset)), ()))
        candidates = [i for i in candidates if np.linalg.norm(self.positions[i]-position) < 2e-6]
        if not candidates:
            return None
        first = candidates[0]
        if any(np.max(abs(self.corrections[:, i]-self.corrections[:, first])) > 2e-6 for i in candidates[1:]):
            raise ValueError('Ambiguous source position')
        return first

    def verify(self, matched):
        # Duplicate source corners may share a single position.
        expected = set(self.buckets)
        actual = {(str(self.names[i]), *np.round(self.positions[i]*100000).astype(int))
                  for i in matched}
        if expected != actual:
            raise ValueError(f'Incomplete source match: {len(expected-actual)} positions')
