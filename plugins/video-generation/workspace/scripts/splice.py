"""Lossless replacement of closed H.264 groups in raw Remotion renders.

Used for isolated visual edits only. Preserve the complete original AAC stream,
including its encoder delay. Check every PTS, DTS, duration and packet payload
before permitting the caller to replace the original. Anything else needs a full render.
"""
import hashlib
from fractions import Fraction
from itertools import islice


class Incompatible(ValueError):
    pass


def require(ok, why):
    if not ok:
        raise Incompatible(why)


def is_idr(packet):
    """An MP4 sync flag alone doesn't guarantee a closed boundary. Require a real IDR slice."""
    data = bytes(packet)
    i = 0
    while i + 4 < len(data):
        size = int.from_bytes(data[i:i + 4], "big")
        i += 4
        if size < 1 or i + size > len(data):
            return False
        if data[i] & 31 == 5:
            return True
        i += size
    return False


def timeline(video):
    """Return the absolute frame numbers at which an all-intra refresh permits a cut."""
    stream = video.streams.video[0]
    extra = stream.codec_context.extradata
    require(stream.codec_context.name == "h264" and extra and extra[0] == 1 and extra[4] & 3 == 3,
            "requires MP4 H.264 with four-byte NAL lengths")
    require(stream.average_rate == 30 and stream.start_time == 0 and stream.frames > 0,
            "requires 30 fps starting at zero")
    tick = Fraction(1, 30) / stream.time_base
    require(tick.denominator == 1, "fractional video clock")
    tick = int(tick)
    cuts, seen = [], set()
    for p in video.demux(stream):
        if not p.size:
            continue
        i = len(seen)
        if not i:
            zero = p.dts
        require(p.pts is not None and p.pts % tick == 0 and p.duration == tick and p.dts == zero + i * tick,
                "irregular clock")
        n = p.pts // tick
        require(0 <= n < stream.frames and n not in seen and (not cuts or n >= cuts[-1]), "non-contiguous frames")
        if p.is_keyframe and is_idr(p):
            require(n == i, "keyframe crosses a group boundary")
            cuts.append(n)
        seen.add(n)
    require(len(seen) == stream.frames and cuts and cuts[0] == 0, "missing frames or initial IDR")
    return cuts + [stream.frames], tick, zero


def windows(path, intervals, total):
    """Expand to independent GOPs. Keep widely separated edits separate."""
    import av
    with av.open(str(path)) as source:
        require(len(source.streams) == 2 and len(source.streams.video) == len(source.streams.audio) == 1
                and source.streams.audio[0].codec_context.name == "aac", "expected one H.264 and one AAC stream")
        cuts, _, _ = timeline(source)
    require(total == cuts[-1] and intervals, "duration changed")
    result = []
    for first, end in sorted(intervals):
        require(0 <= first < end <= total, "invalid edit window")
        first = max(f for f in cuts if f <= first)
        end = min(f for f in cuts if f >= end)
        # One extra browser page pool per range costs more than a short gap.
        if result and first - result[-1][1] < 30:
            result[-1] = (result[-1][0], max(end, result[-1][1]))
        else:
            result.append((first, end))
    return result


def window(path, first, end, total):
    return windows(path, [(first, end)], total)[0]


def streams(container):
    return [(s.type, s.time_base, s.codec_context.extradata) for s in container.streams]


def update(h, packet, *, origin=0):
    h.update(f"{packet.pts - origin}/{packet.dts - origin}/{packet.duration}/{packet.size}/{packet.is_keyframe}:".encode())
    h.update(memoryview(packet))
    # The first AAC packet can carry encoder delay in skip_samples side data.
    # Omitting it could shift the decoded sound despite equal payloads.
    for side in packet.iter_sidedata():
        data = memoryview(side)
        h.update(f":{side.data_type}:{len(data)}:".encode())
        h.update(data)


def audio_key(path):
    """An exact signature for reusing a continuous, already-normalized AAC mix.

    Hash compressed packets rather than decoding the soundtrack. No PyAV, a
    malformed stream or an unsupported layout just requests normal mastering.
    """
    try:
        import av
        with av.open(str(path)) as src:
            if len(src.streams.audio) != 1 or len(src.streams.video) != 1:
                return None
            audio = src.streams.audio[0]
            ctx = audio.codec_context
            if ctx.name != "aac" or not ctx.extradata or not audio.frames:
                return None
            h = hashlib.sha256(ctx.extradata)
            h.update(str((ctx.codec_tag, ctx.sample_rate, ctx.layout.name, audio.time_base, audio.start_time,
                          audio.duration, audio.frames, src.streams.video[0].start_time)).encode())
            n = 0
            for packet in src.demux(audio):
                if packet.size:
                    if packet.is_corrupt:
                        return None
                    h.update(bytes([packet.is_discard]))
                    update(h, packet)
                    n += 1
            return h.hexdigest() if n == audio.frames else None
    except (ImportError, OSError, ValueError, AttributeError, EOFError, TypeError):
        return None


def splice(original, replacement, output, first, end):
    splice_many(original, [(first, end, replacement)], output)


def splice_many(original, ranges, output, *, rendered=None):
    """Check all replacements before touching the source. Mux once, then verify every packet."""
    import av
    from contextlib import ExitStack
    expected = {"video": hashlib.sha256(), "audio": hashlib.sha256()}
    require(bool(ranges), "no replacements")
    if rendered is None:
        rendered = [(first, end) for first, end, _ in ranges]
    require(len(rendered) == len(ranges), "wrong number of rendered ranges")
    runs = [(*span, *limits) for span, limits in zip(ranges, rendered)]
    with av.open(str(original)) as src:
        boundaries, tick, zero = timeline(src)
        source_streams = streams(src)
        last = 0
        for first, end, replacement, origin, stop in runs:
            require(last <= first < end and first in boundaries and end in boundaries, "overlapping or open groups")
            with av.open(str(replacement)) as new:
                other, new_tick, new_zero = timeline(new)
                require(0 <= origin <= first < end <= stop <= boundaries[-1] and stop - origin == other[-1],
                        "wrong replacement frame count")
                require(first - origin in other and end - origin in other, "unverified inner group")
                require(tick == new_tick and zero == new_zero, "video timestamps differ")
                require(src.streams.video[0].codec_context.extradata == new.streams.video[0].codec_context.extradata,
                        "H.264 parameters changed")
            last = end
    with ExitStack() as inputs, av.open(str(original)) as src, av.open(str(output), "w", format="mp4") as mux:
        targets = {s.type: mux.add_stream_from_template(s) for s in src.streams}
        remaining = iter(runs)
        first, end, replacement, origin, stop = next(remaining)
        i = 0
        for packet in src.demux():
            if not packet.size:
                continue
            kind = packet.stream.type
            if kind == "video":
                if i == first:
                    new = inputs.enter_context(av.open(str(replacement)))
                    # Decode-order offsets can be used only after timeline() proved
                    # both retained boundaries are complete groups, including B frames.
                    packets = (p for p in new.demux(new.streams.video[0]) if p.size)
                    chunks = islice(packets, first - origin, end - origin)
                if first <= i < end:
                    packet = next(chunks)
                    packet.pts += origin * tick
                    packet.dts += origin * tick
                    require(packet.dts == i * tick + zero and first * tick <= packet.pts < end * tick,
                            "replacement crossed a boundary")
                i += 1
            update(expected[kind], packet)
            packet.stream = targets[kind]
            mux.mux(packet)
            if kind == "video" and i == end:
                require(next(chunks, None) is None, "excess replacement packets")
                inputs.close()
                first, end, replacement, origin, stop = next(remaining, (boundaries[-1], boundaries[-1] + 1, None, 0, 0))
        require(replacement is None and i == boundaries[-1], "incorrect packet count")
    actual = {kind: hashlib.sha256() for kind in expected}
    with av.open(str(output)) as check:
        require(streams(check) == source_streams, "stream parameters changed during mux")
        for p in check.demux():
            if p.size:
                update(actual[p.stream.type], p)
    for kind in expected:
        require(actual[kind].digest() == expected[kind].digest(), f"mux changed {kind} packets or timestamps")
