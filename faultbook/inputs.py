"""Read a supplied document locally. Never follow paths embedded in a trace."""

import io
import json
import math
import os
import stat
import sys
from contextlib import contextmanager
from pathlib import PurePosixPath

# One v2 record may legitimately contain a 16 MiB tool catalog.
MAX_INPUT = 64 * 1024 * 1024


def _constant(_):
    raise ValueError("non-finite number")


def _float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate property")
    return obj


def parse(raw):
    return json.loads(
        raw, parse_constant=_constant, parse_float=_float, object_pairs_hook=_object
    )


def bounded_read(stream):
    data = stream.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise ValueError("input too large")
    return data


@contextmanager
def _source(path):
    if path == "-":
        yield sys.stdin.buffer
        return
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("expected regular file")
        yield stream


def _archive(data):
    import tarfile

    # Only read the first member into memory. Check every path and type, even
    # for unneeded blobs. No archive entry is extracted to the filesystem.
    result = None
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
            for member in archive:
                path = PurePosixPath(member.name)
                if (
                    path.is_absolute()
                    or ".." in path.parts
                    or "\\" in member.name
                    or not (member.isfile() or member.isdir())
                    or member.issparse()
                ):
                    raise ValueError("unsafe archive member")
                if result is None:
                    if member.name != "atif.jsonl" or not member.isfile():
                        raise ValueError("expected atif.jsonl first")
                    with archive.extractfile(member) as stream:
                        result = bounded_read(stream)
                elif member.name == "atif.jsonl":
                    raise ValueError("duplicate archive document")
    except tarfile.TarError as exc:
        raise ValueError("invalid archive") from exc
    if result is None:
        raise ValueError("empty archive")
    return result


def document(path):
    with _source(path) as stream:
        data = bounded_read(stream)
    if data.startswith(b"\x1f\x8b"):
        import gzip

        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            data = bounded_read(stream)
    elif data.startswith(b"\x28\xb5\x2f\xfd"):
        try:
            from compression import zstd
        except ImportError as exc:
            raise ValueError("Zstandard requires Python 3.14+") from exc
        try:
            with zstd.ZstdFile(io.BytesIO(data)) as stream:
                data = bounded_read(stream)
        except zstd.ZstdError as exc:
            raise ValueError("invalid Zstandard input") from exc
    if data[257:262] == b"ustar" and not data.lstrip().startswith(b"{"):
        data = _archive(data)
    return data
