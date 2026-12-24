"""Remove textual metadata from PNG previews while preserving image data."""
import struct


def strip_png_text(data):
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Not a PNG')
    result = bytearray(data[:8])
    offset = 8
    ended = False
    while offset < len(data):
        if offset + 12 > len(data):
            raise ValueError('Truncated PNG chunk')
        size = struct.unpack_from('>I', data, offset)[0]
        end = offset + size + 12
        if end > len(data):
            raise ValueError('Truncated PNG payload')
        kind = data[offset + 4:offset + 8]
        if kind not in (b'tEXt', b'zTXt', b'iTXt', b'eXIf'):
            result.extend(data[offset:end])
        offset = end
        if kind == b'IEND':
            ended = True
            break
    if not ended or offset != len(data):
        raise ValueError('Invalid PNG ending')
    return bytes(result)
