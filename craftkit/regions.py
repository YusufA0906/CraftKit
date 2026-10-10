"""World trimming: find chunks nobody spent time in, and remove them from the region files.

A region file (region/r.X.Z.mca) holds 32 x 32 chunks: a table of where each chunk sits, then the chunks, each
compressed. Every chunk records InhabitedTime, the ticks players have spent near it. Chunks at or under a threshold
(and outside a margin around spawn) are dropped, the file is rewritten compactly, and the same chunks are dropped
from the entities/ and poi/ files beside it. A dropped chunk is generated afresh if someone goes there.

Command line (from the CraftKit folder):
    python -m craftkit.regions analyse <world folder> [--minutes 0] [--keep 8]
"""
import argparse
import gzip
import struct
import zlib
from pathlib import Path

SECTOR = 4096
_KEY = b"\x04\x00\x0dInhabitedTime"                    # a long tag with that name, as it sits in the chunk's data
TICKS_PER_MINUTE = 1200


def region_dirs(world):
    """Every region folder of a world (the Overworld's, and the Nether's and End's wherever this version keeps them)."""
    world = Path(world)
    found = [world / "region"] + sorted(p for p in world.rglob("region") if p.is_dir() and p != world / "region")
    return [d for d in found if d.is_dir()]


def _header(data):
    """[(offset in sectors, sector count)] for the 1024 chunk slots of a region file."""
    return [(int.from_bytes(data[i:i + 3], "big"), data[i + 3]) for i in range(0, SECTOR, 4)]


def _inhabited(data, offset, count):
    """A chunk's InhabitedTime in ticks; None when it can't be read (those chunks are always kept)."""
    start = offset * SECTOR
    if start + 5 > len(data):
        return None
    length, kind = struct.unpack(">IB", data[start:start + 5])
    raw = data[start + 5:start + 4 + length]
    try:
        body = zlib.decompress(raw) if kind == 2 else gzip.decompress(raw) if kind == 1 else raw if kind == 3 else None
    except (zlib.error, OSError, EOFError):
        return None
    if body is None:                                    # stored outside the file, or a compression this can't read
        return None
    at = body.find(_KEY)
    return struct.unpack(">q", body[at + len(_KEY):at + len(_KEY) + 8])[0] if at >= 0 and at + len(_KEY) + 8 <= len(body) else None


def _coords(path):
    """The region's X and Z from its file name (r.X.Z.mca)."""
    parts = Path(path).name.split(".")
    return int(parts[1]), int(parts[2])


def scan(path, threshold, keep):
    """Slot numbers of the chunks in one region file that can go. keep(chunk_x, chunk_z) -> True protects a chunk."""
    data = Path(path).read_bytes()
    if len(data) < 2 * SECTOR:
        return [], 0, 0
    rx, rz = _coords(path)
    drop, total, sectors = [], 0, 0
    for slot, (offset, count) in enumerate(_header(data)):
        if not offset or not count:
            continue
        total += 1
        ticks = _inhabited(data, offset, count)
        if ticks is not None and ticks <= threshold and not keep(rx * 32 + slot % 32, rz * 32 + slot // 32):
            drop.append(slot)
            sectors += count
    return drop, total, sectors * SECTOR


def analyse(world, minutes=0, keep_chunks=8, spawn=(0, 0), progress=lambda done, total: None, cancelled=lambda: False):
    """What trimming would do: {"chunks", "removable", "bytes", "files", "plan": {region file: [slots]}}."""
    cx, cz = spawn[0] >> 4, spawn[1] >> 4
    keep = lambda x, z: abs(x - cx) <= keep_chunks and abs(z - cz) <= keep_chunks
    files_ = [f for d in region_dirs(world) for f in sorted(d.glob("r.*.*.mca"))]
    out = {"chunks": 0, "removable": 0, "bytes": 0, "files": len(files_), "plan": {}}
    for i, f in enumerate(files_, 1):
        if cancelled():
            from . import net
            raise net.Cancelled()
        # the spawn margin only applies to the Overworld's own region folder
        drop, total, size = scan(f, minutes * TICKS_PER_MINUTE, keep if f.parent == Path(world) / "region" else (lambda x, z: False))
        out["chunks"] += total
        out["removable"] += len(drop)
        out["bytes"] += size
        if drop:
            out["plan"][str(f)] = drop
        progress(i, len(files_))
    return out


def _rewrite(path, drop):
    """Write a region file again without the given slots (compactly). An emptied file is deleted. Returns bytes saved."""
    path = Path(path)
    if not path.exists():
        return 0
    data = path.read_bytes()
    if len(data) < 2 * SECTOR:
        return 0
    drop = set(drop)
    header, stamps = _header(data), data[SECTOR:2 * SECTOR]
    locations, times, body, at = bytearray(SECTOR), bytearray(SECTOR), bytearray(), 2
    for slot, (offset, count) in enumerate(header):
        if not offset or not count or slot in drop:
            continue
        chunk = data[offset * SECTOR:(offset + count) * SECTOR].ljust(count * SECTOR, b"\x00")
        locations[slot * 4:slot * 4 + 4] = at.to_bytes(3, "big") + bytes([count])
        times[slot * 4:slot * 4 + 4] = stamps[slot * 4:slot * 4 + 4]
        body += chunk
        at += count
    before = len(data)
    if not body:
        path.unlink()
        return before
    part = path.with_name(path.name + ".part")
    part.write_bytes(bytes(locations) + bytes(times) + bytes(body))
    part.replace(path)
    return before - path.stat().st_size


def trim(plan, log=print, progress=lambda done, total: None):
    """Carry out analyse()'s plan. Returns {"chunks", "bytes"} actually removed."""
    saved, chunks = 0, 0
    for i, (f, slots) in enumerate(plan.items(), 1):
        f = Path(f)
        saved += _rewrite(f, slots)
        for side in ("entities", "poi"):                # what lived in those chunks goes with them
            saved += _rewrite(f.parent.parent / side / f.name, slots)
        chunks += len(slots)
        progress(i, len(plan))
    log(f"Removed {chunks} chunks.")
    return {"chunks": chunks, "bytes": saved}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("analyse",))
    ap.add_argument("world")
    ap.add_argument("--minutes", type=float, default=0)
    ap.add_argument("--keep", type=int, default=8)
    a = ap.parse_args()
    got = analyse(a.world, a.minutes, a.keep)
    print({k: v for k, v in got.items() if k != "plan"}, "| region files touched:", len(got["plan"]))


if __name__ == "__main__":
    main()
