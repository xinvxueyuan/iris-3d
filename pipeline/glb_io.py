"""Read and write the two-chunk binary glTF files used by this pipeline."""
import json
import struct


def read_glb(path):
    with path.open("rb") as stream:
        magic, version, length, n, kind = struct.unpack("<4sIII4s", stream.read(20))
        assert (magic, version, kind) == (b"glTF", 2, b"JSON")
        data = json.loads(stream.read(n))
        n, kind = struct.unpack("<I4s", stream.read(8))
        assert kind == b"BIN\0"
        binary = bytearray(stream.read(n))
        assert stream.tell() == length and not stream.read(1)
        assert len(binary) == n
    return data, binary


def write_glb(path, data, binary):
    raw = json.dumps(data, separators=(",", ":")).encode()
    raw += b" " * (-len(raw) % 4)
    assert len(binary) % 4 == 0
    with path.open("wb") as stream:
        stream.write(struct.pack("<4sIII4s", b"glTF", 2, 28+len(raw)+len(binary), len(raw), b"JSON"))
        stream.write(raw)
        stream.write(struct.pack("<I4s", len(binary), b"BIN\0"))
        stream.write(binary)


def promote_skinned_meshes(path):
    # Blender parents our five skins to an identity armature container. Keep
    # joints there, but avoid implicit parent transforms on skinned meshes.
    data, binary = read_glb(path)
    nodes = data["nodes"]
    assert len(data["scenes"]) == 1
    roots = data["scenes"][0]["nodes"]
    for root in list(roots):
        node = nodes[root]
        for child in list(node.get("children", [])):
            if "skin" not in nodes[child]:
                continue
            assert not set(node).intersection({"matrix","rotation","translation","scale"})
            node["children"].remove(child)
            roots.append(child)
        if not node.get("children"):
            node.pop("children", None)
    assert all(i in roots for i,n in enumerate(nodes) if "skin" in n)
    write_glb(path, data, binary)
