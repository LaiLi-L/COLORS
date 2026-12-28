"""Read one stored HDF5 member without unpacking a release or importing its code."""

from contextlib import contextmanager
from hashlib import sha256
import io
import json
import os
from zipfile import ZIP_STORED, ZipFile

from .protocol import require

PREFIX = "runs/cubes-easy/train50/"


def _member(archive, name):
    key = PREFIX + name
    require(archive.namelist().count(key) == 1, f"Missing or duplicate {key}")
    return archive.getinfo(key)


def metadata(archive, name):
    item = _member(archive, name)
    require(item.file_size <= 1 << 20, "Oversized demonstration receipt")
    return json.loads(archive.read(item))


class _Slice(io.RawIOBase):
    """Read-only, bounded random access. Each open shard owns its file handle."""

    def __init__(self, stream, offset, size):
        self.stream = stream
        self.start = offset
        self.size = size
        self.pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=os.SEEK_SET):
        base = {os.SEEK_SET: 0, os.SEEK_CUR: self.pos, os.SEEK_END: self.size}
        require(whence in base and base[whence] + offset >= 0, "Invalid seek")
        self.pos = base[whence] + offset
        return self.pos

    def readinto(self, buf):
        n = min(len(buf), self.size - self.pos)
        if n <= 0:
            return 0
        self.stream.seek(self.start + self.pos)
        count = self.stream.readinto(memoryview(buf)[:n])
        self.pos += count
        return count


@contextmanager
def shard(path, receipt, *, verify):
    """Only the original, unencrypted ZIP_STORED layout supports direct seeking."""
    with path.open("rb") as stream, ZipFile(stream) as archive:
        name = receipt["file"]
        item = _member(archive, name)
        require(
            item.compress_type == ZIP_STORED
            and item.file_size == item.compress_size == receipt["bytes"]
            and not (item.flag_bits & 1),
            "Expected an uncompressed CUBES-COLORS archive member of the recorded size",
        )
        require(
            metadata(archive, name[:-5] + ".json") == receipt, "Inconsistent receipt"
        )
        # ZipFile.open parses local headers, including optional ZIP64 fields.
        # A stored member starts at the underlying file's current position.
        with archive.open(item):
            offset = stream.tell()
        with _Slice(stream, offset, item.file_size) as view:
            if verify:
                checksum = sha256()
                while block := view.read(4 << 20):
                    checksum.update(block)
                require(
                    view.tell() == item.file_size
                    and checksum.hexdigest() == receipt["sha256"],
                    "Damaged CUBES-COLORS demonstration file",
                )
                view.seek(0)
            yield view
