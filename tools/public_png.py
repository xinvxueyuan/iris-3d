"""Copy a PNG without private render metadata, preserving pixels and profiles."""
import struct
import zlib


def copy_public_png(source, target):
    with source.open('rb') as inp, target.open('xb') as out:
        signature = inp.read(8)
        if signature != b'\x89PNG\r\n\x1a\n':
            raise ValueError('Invalid PNG signature')
        out.write(signature)
        while True:
            header = inp.read(8)
            if len(header) != 8:
                raise ValueError('Truncated PNG')
            length, kind = struct.unpack('>I4s', header)
            data, checksum = inp.read(length), inp.read(4)
            if len(data) != length or len(checksum) != 4:
                raise ValueError('Truncated PNG chunk')
            if struct.unpack('>I', checksum)[0] != zlib.crc32(kind+data):
                raise ValueError('PNG checksum mismatch')
            if kind not in (b'tEXt', b'zTXt', b'iTXt', b'eXIf', b'tIME'):
                out.write(header+data+checksum)
            if kind == b'IEND':
                if inp.read(1):
                    raise ValueError('Unexpected trailing PNG data')
                return
