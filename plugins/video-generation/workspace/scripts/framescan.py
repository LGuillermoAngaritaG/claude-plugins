"""Optional measurements for incremental QC of our 30 fps AVC masters.

This is evidence, never a QC pass. The caller checks the complete rolling
picture sequence, thresholds, timelines and current soundtrack on every edit.
Any miss, uncertain boundary or decoder discrepancy takes the full scan.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
import zlib

import numpy as np

from inputs import code, content, digest, stamp, tools
from splice import Incompatible, audio_key, require, timeline, update

# One 1080p grid is 5,184 bytes. Allow a 35-minute episode, with one copy
# of its grids in memory. Larger parts still use streaming full checks.
LIMIT = 320 << 20
CHUNK = 1 << 20
GUARD = 6
FF = ["ffmpeg", "-nostdin", "-xerror", "-nostats", "-hide_banner", "-threads", "4", "-filter_threads", "2"]
EVENT = re.compile(r"(?:freeze|black)_(?:start|end):\s*-?[\d.]+")
SOUND = re.compile(r"silence_(?:start|end):\s*-?[\d.]+|I:\s+-?(?:[\d.]+|inf) LUFS|Peak:\s+-?(?:[\d.]+|inf) dBFS")
MISS = (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, AttributeError, ArithmeticError,
        ImportError, subprocess.SubprocessError, zlib.error)


def miss_reason(error):
    if isinstance(error, FileNotFoundError):
        return "no prior scan"
    if isinstance(error, Incompatible):
        return str(error)
    return type(error).__name__


def read_grids(handle, length):
    """Inflate directly into the edit buffer with a strict decoded length."""
    dec = zlib.decompressobj()
    grids = bytearray(length)
    pos = 0
    while data := handle.read(CHUNK):
        while data:
            require(not dec.eof, "trailing evidence")
            chunk = dec.decompress(data, min(CHUNK, length - pos + 1))
            end = pos + len(chunk)
            require(end <= length and not dec.unused_data, "oversize evidence")
            grids[pos:end] = chunk
            pos = end
            data = dec.unconsumed_tail
    require(dec.eof and pos == length, "truncated evidence")
    return grids


def write_grids(handle, raw):
    encoder = zlib.compressobj(1)
    data = memoryview(raw)
    for pos in range(0, len(data), CHUNK):
        handle.write(encoder.compress(data[pos:pos + CHUNK]))
    handle.write(encoder.flush())


def groups(path, width, height, total):
    """Identify closed groups using verified decode and presentation order."""
    import av
    metadata = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", path]
    ))["streams"][0]
    require(metadata.get("field_order") == "progressive" and not metadata.get("side_data_list")
            and not metadata.get("tags", {}).get("rotate"), "interlaced or transformed video")
    with av.open(str(path)) as src:
        require(len(src.streams) == 2 and len(src.streams.video) == len(src.streams.audio) == 1, "tracks")
        stream = src.streams.video[0]
        c = stream.codec_context
        require((c.width, c.height) == (width, height) and not (width % 2 or height % 2)
                and stream.frames == total and c.codec_tag == "avc1" and c.pix_fmt == "yuv420p"
                and c.color_range == 1 and max(width, height) <= 4096, "picture format")
        cuts, tick, zero = timeline(src)
        config = digest(c.extradata.hex(), c.color_range, c.colorspace, c.color_trc, c.color_primaries,
                        str(stream.time_base), str(stream.sample_aspect_ratio), tick, zero)
    result = []
    with av.open(str(path)) as src:
        packets = src.demux(src.streams.video[0])
        for a, b in zip(cuts, cuts[1:]):
            h = hashlib.sha256()
            for pos in range(a, b):
                p = next(packets, None)
                require(p and p.size and not p.is_corrupt and not p.is_discard, "incomplete group")
                # In-band SPS/PPS, field changes and open groups must never
                # carry decoder state from a previous, differently coded GOP.
                data, i, slices = memoryview(p), 0, 0
                while i + 4 < len(data):
                    n = int.from_bytes(data[i:i + 4], "big")
                    kind = data[i + 4] & 31
                    require(n > 0 and kind in (6, 5 if pos == a else 1), "unexpected NAL")
                    slices += kind != 6
                    i += 4 + n
                require(i == len(data) and slices == 1, "requires a single slice per frame")
                # Within one closed group the decode and display clocks are
                # relative to its IDR. Keep the absolute interval separately.
                update(h, p, origin=a * tick)
            result.append([a, b, h.hexdigest()])
    return config, result, av.__version__


def shoulder(grids, start, end, left, portrait):
    """Pick a likely reset near the edit. Only FFmpeg at original resolution can prove it."""
    # Limit the search to ten seconds, including a static UI just before a cut.
    if left:
        start = max(start, end - 300)
    else:
        end = min(end, start + 300)
    rows = grids[start:end].astype(np.int16)
    motion = np.abs(np.diff(rows, axis=0)).mean(axis=1)
    if portrait:
        motion[rows[1:].mean(axis=1) <= 18] = 0
    hits = np.flatnonzero(motion > 0.22)
    # Small text fades can clear the native detector's reset threshold even
    # when downscaling hides most of the motion. Try the strongest available
    # pair instead of an arbitrary quiet frame at the ten-second cutoff.
    # This is only a seek hint. The native reset proof below is unchanged.
    if not len(hits) and len(motion) and motion.max() > 0 and (start > 0 if left else end < len(grids)):
        hits = np.flatnonzero(motion == motion.max())
    if not len(hits):
        return start if left else end
    if left:
        return max(start, start + int(hits[-1]) - 2)
    return min(end, start + int(hits[0]) + 4)


def relocate(groups, old, grids, size, total, prior, events):
    """Keep a verified prefix and a suffix translated by exactly one frame delta.

    Leave a nonempty edit on both clocks. Even when the change is a pure
    insertion or deletion, remeasure a shared group at the new join.
    Only spans wholly inside a verified run have a known new clock.
    """
    delta = total - prior
    start = 0
    same = []
    for new, prev in zip(groups, old):
        if prev != new or new[1] >= min(total, prior):
            break
        start = new[1]
        same.append(new)
    end = total
    for new, prev in zip(reversed(groups), reversed(old)):
        a, b, key = new
        if a <= start or a - delta <= start or prev != [a - delta, b - delta, key]:
            break
        same.append(new)
        end = a
    require(0 < end - start < 0.75 * total and (end - start) * size <= 64 << 20, "large shift")
    # Neither the search for unchanged shoulders nor the final detector
    # can sample the gap until refresh() has supplied every new grid.
    grids[start * size:(end - delta) * size] = bytearray((end - start) * size)
    require(len(grids) == total * size, "inconsistent shift")
    if events:
        previous_end = end - delta
        require(outside(events, start, previous_end, prior), "native events near shifted window")
        # The native detectors report seconds. Transport only frame-aligned
        # timestamps. The second outside() check includes the new shoulders.
        shifted = []
        for line in events.splitlines():
            require(EVENT.fullmatch(line), "unsupported native event")
            label, value = line.split(":")
            t = float(value)
            frame = round(t * 30)
            require(0 <= frame <= prior and abs(t - frame / 30) < 1e-6, "uncertain native clock")
            shifted.append(line if frame < start else f"{label}: {(frame + delta) / 30:.6f}")
        events = "\n".join(shifted)
    return same, events


def windows(groups, old, total, grids, portrait):
    """Surround changed groups with matching shoulders. Merge nearby intervals."""
    same = {tuple(group) for group in old}
    changes = []
    for a, b, key in groups:
        if (a, b, key) in same:
            continue
        if changes and a - changes[-1][1] <= 2 * GUARD + 30:
            changes[-1][1] = b
        else:
            changes.append([a, b])
    spans = []
    for i, (a, b) in enumerate(changes):
        start = (changes[i-1][1] + a) // 2 if i else 0
        end = (b + changes[i+1][0]) // 2 if i + 1 < len(changes) else total
        lo = shoulder(grids, start, a, True, portrait) if a else 0
        hi = shoulder(grids, b, end, False, portrait) if b < total else total
        spans.append((lo, a, b, hi))
    return spans


def reset(diffs, levels, portrait):
    """Prove FFmpeg's reference has reset within two unchanged adjacent frames.

    After A the reference R is within 0.0001 of A, or R is A. In 8-bit 4:2:0
    the Y-only mean absolute difference between A and B exceeding
    2 * 0.0001 * 256 * 1.5 = 0.0768 forces distance(R, B) > 0.0001
    by the triangle inequality. B therefore becomes the new reference.
    Require extra margin. A black frame (98% Y <= 22) has mean at most
    26.66, so YAVG > 30 also resets the portrait black detector.
    See FFmpeg 8.1 vf_freezedetect.c, vf_blackdetect.c and vf_signalstats.c.
    """
    return any(d > 0.12 and (not portrait or y > 30) for d, y in zip(diffs[1:], levels[1:]))


def outside(log, lo, hi, total):
    """Retain fully disjoint native spans, including an intentional closing recap."""
    opened = {}
    last = {}
    for line in log.splitlines():
        if not EVENT.fullmatch(line):
            return False
        name, value = line.split(":")
        kind, edge = name.split("_")
        t = 30 * float(value)
        if not last.get(kind, 0) <= t <= total + 0.00003:
            return False
        last[kind] = t
        if edge == "start":
            if kind in opened:
                return False
            opened[kind] = t
        elif kind not in opened or (opened[kind] <= hi + 1 and t >= lo - 1):
            return False
        else:
            del opened[kind]
    # A final freeze may still be open at EOF.
    return all(start > hi + 1 for start in opened.values())


def refresh(path, bounds, total, size, portrait, filters, grids):
    """Recheck native pixels across both boundaries. Keep a single global grid clock."""
    lo, first, last, hi = bounds
    left, right = first - lo, hi - last
    count = hi - lo
    prefix = min(GUARD, left) if lo else 0
    suffix = min(GUARD, right) if hi < total else 0
    select = f"lt(n,{prefix})+gte(n,{count - suffix})"
    analysis = (f"split[main][guard];[guard]select='{select}',signalstats,"
                "metadata=print:key=lavfi.signalstats.YDIF,metadata=print:key=lavfi.signalstats.YAVG,nullsink;[main]")
    graph = ",".join(filters[:-1] + [analysis + filters[-1]])
    result = subprocess.run([*FF, "-ss", f"{lo/30:.9f}", "-t", f"{count/30:.9f}", "-i", str(path),
                             "-map", "0:v:0", "-an", "-vf", graph, "-fps_mode", "passthrough",
                             "-f", "rawvideo", "pipe:1"], capture_output=True, check=True)
    raw, text = memoryview(result.stdout), result.stderr.decode(errors="replace")
    require(len(raw) == count * size and not EVENT.search(text), "native finding or frame count")
    diffs, levels = ([float(x) for x in re.findall(r"lavfi\.signalstats\." + key + r"=(\S+)", text)]
                     for key in ("YDIF", "YAVG"))
    require(len(diffs) == len(levels) == prefix + suffix, "missing guard measurements")
    require(lo == 0 or reset(diffs[:prefix], levels[:prefix], portrait), "left guard")
    require(hi == total or reset(diffs[prefix:], levels[prefix:], portrait), "right guard")
    require(raw[:left * size] == grids[lo * size:first * size]
            and raw[(count - right) * size:] == grids[last * size:hi * size], "guard mismatch")
    memoryview(grids)[first * size:last * size] = raw[left * size:(count - right) * size]


class Picture:
    @classmethod
    def prepare(cls, path, cache, width, height, total, size, filters, stats=None):
        try:
            require(total and total * size <= LIMIT and min(width, height) > 0, "outside grid size limits")
            return cls(path, cache, width, height, total, size, filters)
        except MISS as error:
            if stats is not None:
                stats["reason"] = miss_reason(error)
            return None

    def __init__(self, path, cache, width, height, total, size, filters):
        self.path, self.cache, self.total, self.size = path, cache, total, size
        self.portrait, self.filters = height > width, filters
        self.source = stamp(path)
        version = subprocess.check_output(["ffmpeg", "-version"]).decode()
        require(re.match(r"ffmpeg version (?:n)?8\.1(?:\.|\s|[-_])", version), "unverified FFmpeg version")
        configuration, self.groups, av = groups(path, width, height, total)
        self.key = digest(code(__file__, *[Path(__file__).with_name(f) for f in ("qc.py", "splice.py")]),
                          tools("ffmpeg", "ffprobe"), version, configuration, av, width, height, size, filters)
        self.decoded = total
        self.audio = audio_key(path)
        self.sound_reused = False
        self.previous_strips, self.strips = {}, {}

    def strip(self, at, box, out, render):
        """Only skip extraction of the same four frames from verified, closed groups.

        The detector has already found this flicker again. Never let a stale
        or damaged JPEG take the place of the frames the reviewer needs.
        """
        support = [g for g in self.groups if g[0] < at + 2 and g[1] > at - 2]
        key = digest(self.key, at, box, support)
        old = self.previous_strips.get(key)
        if old and old == content(out):
            self.strips[key] = old
            return True
        render()
        self.strips[key] = content(out)
        return False

    def reuse(self, audio, stats=None, measured=None):
        try:
            return self._reuse(audio, measured)
        except MISS as error:
            if stats is not None:
                stats["reason"] = miss_reason(error)
            return None

    def _reuse(self, audio, measured):
        with (measured or self.cache).open("rb") as handle:
            header = json.loads(handle.readline(1 << 20))
            proof = header.pop("proof")
            require(header["key"] == self.key, "configuration changed")
            prior = header["frames"]
            require(type(prior) is int and 0 < prior * self.size <= LIMIT, "invalid grid count")
            old = header["groups"]
            if measured:
                require(prior == self.total and old == self.groups, "master picture changed")
            grids = read_grids(handle, prior * self.size)
            require(proof == digest(header, hashlib.sha256(grids).hexdigest()), "damaged picture evidence")
        native = header["events"]
        if prior != self.total:
            old, native = relocate(self.groups, old, grids, self.size, self.total, prior, native)
        runs = windows(self.groups, old, self.total,
                       np.frombuffer(grids, np.uint8).reshape(self.total, self.size), self.portrait)
        decoded = sum(hi - lo for lo, _, _, hi in runs)
        require(decoded < 0.75 * self.total and decoded * self.size <= 64 << 20 and len(runs) <= 4, "large edit")
        for bounds in runs:
            require(outside(native, bounds[0], bounds[-1], self.total), "overlapping native span")
            refresh(self.path, bounds, self.total, self.size, self.portrait, self.filters, grids)
        # Reuse only the measurements, never a pass/fail decision. Even a
        # previously rejected silent span must be checked against today's scenes.
        levels = header.get("levels")
        same = (not measured and prior == self.total and self.audio and self.audio == header.get("audio") and isinstance(levels, str)
                and " LUFS" in levels and " dBFS" in levels)
        if not same:
            run = subprocess.run([*FF, "-i", str(self.path), "-vn", *audio], capture_output=True, check=True)
            levels = run.stderr.decode(errors="replace")
        require(stamp(self.path) == self.source, "master changed")
        self.decoded = self.total if measured else decoded
        self.sound_reused = bool(same)
        if prior == self.total and isinstance(header.get("strips"), dict):
            self.previous_strips = header["strips"]
        return grids, native + "\n" + levels

    def save(self, raw, log):
        try:
            if len(raw) != self.total * self.size or stamp(self.path) != self.source:
                return
            header = dict(key=self.key, source=self.source, groups=self.groups, decoded=self.decoded, frames=self.total,
                          events="\n".join(EVENT.findall(log)), audio=self.audio, levels="\n".join(SOUND.findall(log)),
                          strips=self.strips)
            header["proof"] = digest(header, hashlib.sha256(raw).hexdigest())
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.cache.parent, prefix=".qc-", delete=False) as handle:
                tmp = Path(handle.name)
                try:
                    handle.write(json.dumps(header, separators=(",", ":")).encode() + b"\n")
                    write_grids(handle, raw)
                    handle.close()
                    tmp.replace(self.cache)
                finally:
                    tmp.unlink(missing_ok=True)
        except OSError:
            pass  # Evidence is optional. The full scan remains authoritative.
