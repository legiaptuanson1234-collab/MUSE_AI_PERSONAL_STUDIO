"""Dựng một video từ danh sách đoạn hình, lớp chữ/ảnh và tiếng. Chạy bằng Python có PyAV. Không dùng GPU, không gọi mạng.

Cách dùng: python -I edit_video.py viec.json ket_qua.mp4
In ra từng dòng số từ 0 tới 1 là phần đã xong. File nguồn chỉ được đọc.
Mọi mốc thời gian quy ra số khung hình y như trang Dựng video (dungphim.js) để hình xem trước và bản xuất khớp nhau.
"""
import json
import math
import sys
from fractions import Fraction

import av
from av.filter import Graph

RATE, BLOCK = 48000, 1024
job = json.loads(open(sys.argv[1], encoding="utf-8").read())
W, H, FPS = job["width"], job["height"], job["fps"]
CLIPS, LAYERS, SOUNDS = job["clips"], job["layers"], job["sounds"]
WIPES = {"fade": "fade", "black": "fadeblack", "white": "fadewhite", "slideleft": "slideleft", "slideup": "slideup", "wipe": "wipeleft", "circle": "circleopen"}


def nearest(v):
    return math.floor(v + .5)


def even(v):
    return max(2, nearest(v / 2) * 2)


def plan():
    """Số khung, chỗ bắt đầu và phần chồng lên đoạn trước của từng đoạn."""
    end = 0
    for n, c in enumerate(CLIPS):
        length = (c["to"] - c["from"]) / c["speed"] if c["kind"] == "video" else c["hold"]
        c["n"] = max(1, nearest(length * FPS))
        c["lap"] = min(nearest(c["trans_s"] * FPS), c["n"] // 2, CLIPS[n - 1]["n"] // 2) if n and c["trans"] in WIPES else 0
        c["at"] = end - c["lap"]
        end = c["at"] + c["n"]
    return end


def chain(graph, first, *steps):
    last = first
    for name, args in steps:
        node = graph.add(name, args) if args else graph.add(name)
        last.link_to(node)
        last = node
    return last


def source(graph, width, height, fmt):
    return graph.add("buffer", f"video_size={width}x{height}:pix_fmt={fmt}:time_base=1/{FPS}:frame_rate={FPS}/1:pixel_aspect=1/1")


def drain(graph):
    while True:
        try:
            yield graph.pull()
        except (av.error.BlockingIOError, av.error.EOFError):
            return


# --- Hình ----------------------------------------------------------------------------------------------------

def shaper(frame, clip):
    """Bộ lọc đưa một khung nguồn về đúng khung hình ra: xoay, cắt hoặc chừa viền, phóng, dời, lật, chỉnh màu."""
    turn = round(getattr(frame, "rotation", 0) or 0) % 360
    iw, ih = (frame.height, frame.width) if turn in (90, 270) else (frame.width, frame.height)
    graph = Graph()
    first = graph.add("buffer", f"video_size={frame.width}x{frame.height}:pix_fmt={frame.format.name}:time_base=1/{FPS}:pixel_aspect=1/1")
    steps = {90: [("transpose", "cclock")], 270: [("transpose", "clock")], 180: [("hflip", ""), ("vflip", "")]}.get(turn, [])
    if clip["flip"]:
        steps.append(("hflip", ""))
    head = chain(graph, first, *steps) if steps else first
    matrix = ":out_color_matrix=bt709:out_range=tv"
    if frame.format.is_rgb:
        pass
    elif int(frame.colorspace) == 2:  # nguồn không ghi hệ màu: trình duyệt coi video từ 720 điểm là BT.709
        matrix = f":in_color_matrix={'bt709' if min(iw, ih) >= 720 else 'bt601'}" + matrix

    def placed(node, cover, zoom, dx, dy, blur=False):
        k = (max if cover else min)(W / iw, H / ih) * zoom
        sw, sh = even(iw * k), even(ih * k)
        left, top = nearest(((W - sw) / 2 + dx * W) / 2) * 2, nearest(((H - sh) / 2 + dy * H) / 2) * 2
        cx, cy, px, py = max(0, -left), max(0, -top), max(0, left), max(0, top)
        cw, ch = min(sw - cx, W - px), min(sh - cy, H - py)
        if cw < 2 or ch < 2:  # dời hẳn ra ngoài khung
            return chain(graph, node, ("scale", f"{W}:{H}{matrix}"), ("format", "yuv420p"), ("lutyuv", "y=16:u=128:v=128")), 0, 0
        done = chain(graph, node, ("scale", f"{sw}:{sh}:flags=bicubic{matrix}"), ("format", "yuv420p"), ("crop", f"{cw}:{ch}:{cx}:{cy}"), *([("gblur", f"sigma={W / 36:.1f}")] if blur else []))
        return done, px, py

    if clip["fit"] == "blur":
        fork = graph.add("split")
        head.link_to(fork)
        back = graph.add("scale", f"{iw}:{ih}")
        fork.link_to(back, 0, 0)
        front = graph.add("scale", f"{iw}:{ih}")
        fork.link_to(front, 1, 0)
        under, _, _ = placed(back, True, 1, 0, 0, True)
        over, px, py = placed(front, False, clip["zoom"], clip["x"], clip["y"])
        last = graph.add("overlay", f"{px}:{py}:format=yuv420")
        under.link_to(last, 0, 0)
        over.link_to(last, 0, 1)
    else:
        over, px, py = placed(head, clip["fit"] == "cover", clip["zoom"], clip["x"], clip["y"])
        last = chain(graph, over, ("pad", f"{W}:{H}:{px}:{py}:black"))
    light, contrast, color, warm = clip["light"], clip["contrast"], clip["color"], clip["warm"]
    if (light, contrast, color, warm) != (0, 1, 1, 0):
        last = chain(graph, last, ("lutyuv", f"y='clip((val-125.5)*{contrast}+125.5+{light * 219},16,235)':u='clip((val-128)*{color}+128-{warm * 224},16,240)':v='clip((val-128)*{color}+128+{warm * 224},16,240)'"))
    chain(graph, last, ("setsar", "1"), ("format", "yuv420p"), ("buffersink", ""))
    graph.configure()
    return graph


def pictures(clip):
    """Từng khung hình ra của một đoạn."""
    with av.open(clip["path"]) as c:
        stream = c.streams.video[0]
        stream.thread_type = "AUTO"
        base = float((stream.start_time or 0) * stream.time_base)
        if clip["kind"] != "image" and clip["from"] > 1:
            c.seek(int((clip["from"] + base) * 1_000_000))
        frames = c.decode(stream)
        now, after = None, next(frames, None)
        graph = shown = None
        for n in range(clip["n"]):
            at = clip["from"] + (n / FPS * clip["speed"] if clip["kind"] == "video" else 0)
            moved = shown is None
            while after is not None and (now is None or (after.time or 0) - base <= at + .002):
                now, after, moved = after, next(frames, None), True
            if now is None:
                raise ValueError("Không đọc được hình trong một đoạn.")
            if moved:
                graph = graph or shaper(now, clip)
                now.pts, now.time_base = n, Fraction(1, FPS)
                graph.push(now)
                shown = graph.pull()
            yield shown


def restamp(frame, n):
    """Cùng một khung có thể hiện nhiều lần; bộ lọc và bộ nén chép lại mốc giờ lúc nhận nên đổi tại chỗ được."""
    frame.pts, frame.time_base = n, Fraction(1, FPS)
    return frame


def blended(old, new, kind):
    graph = Graph()
    a, b = source(graph, W, H, "yuv420p"), source(graph, W, H, "yuv420p")
    mix = graph.add("xfade", f"transition={WIPES[kind]}:duration={len(old) / FPS:.6f}:offset=0")
    a.link_to(mix, 0, 0)
    b.link_to(mix, 0, 1)
    chain(graph, mix, ("format", "yuv420p"), ("buffersink", ""))
    graph.configure()
    for n in range(len(old)):
        a.push(restamp(old[n], n))
        b.push(restamp(new[n], n))
    a.push(None)
    b.push(None)
    out = list(drain(graph))[:len(old)]
    return out + [new[-1]] * (len(old) - len(out))


def film():
    tail = []
    for n, clip in enumerate(CLIPS):
        keep = CLIPS[n + 1]["lap"] if n + 1 < len(CLIPS) else 0
        frames, head, rest = pictures(clip), [], []
        for i, frame in enumerate(frames):
            if i < clip["lap"]:
                head.append(frame)
                if i == clip["lap"] - 1:
                    yield from blended(tail, head, clip["trans"])
            elif i >= clip["n"] - keep:
                rest.append(frame)
            else:
                yield frame
        tail = rest


class Overlays:
    """Chồng chữ và ảnh. Mỗi khi tập lớp đang hiện đổi thì dựng bộ lọc mới."""

    def __init__(self):
        for n, layer in enumerate(LAYERS):
            layer["id"] = n
            layer["a"], layer["b"] = nearest(layer["start"] * FPS), max(nearest(layer["start"] * FPS) + 1, nearest(layer["end"] * FPS))
            with av.open(layer["path"]) as c:
                layer["image"] = next(c.decode(video=0)).reformat(format="rgba")
        self.now, self.graph, self.main, self.live = (), None, None, []

    def build(self, active, n):
        graph = Graph()
        self.main = last = source(graph, W, H, "yuv420p")
        self.live, still = [], []
        for layer in active:
            image, moving = layer["image"], layer["anim"] != "none"
            feed = source(graph, image.width, image.height, "rgba")
            start, length = layer["a"] / FPS, (layer["b"] - layer["a"]) / FPS
            d = min(.3, length / 3)
            steps = [("fade", f"t=in:st={start:.6f}:d={d:.6f}:alpha=1"), ("fade", f"t=out:st={start + length - d:.6f}:d={d:.6f}:alpha=1")] if moving else []
            top = chain(graph, feed, *steps, ("scale", "out_color_matrix=bt709:out_range=tv"), ("format", "yuva420p"))
            y = f"'{layer['y']}+{H * .04:.1f}*pow(1-min(1,(t-{start:.6f})/{d:.6f}),2)'" if layer["anim"] == "rise" else str(layer["y"])
            over = graph.add("overlay", f"x={layer['x']}:y={y}:eval=frame:format=yuv420")
            last.link_to(over, 0, 0)
            top.link_to(over, 0, 1)
            last = over
            (self.live if moving else still).append((feed, image))
        chain(graph, last, ("format", "yuv420p"), ("buffersink", ""))
        graph.configure()
        for feed, image in still:  # ảnh đứng yên: gửi một lần, overlay tự giữ
            feed.push(restamp(image, n))
            feed.push(None)
        self.graph = graph

    def close(self):
        if self.graph:
            self.main.push(None)
            for feed, _ in self.live:
                feed.push(None)
            yield from drain(self.graph)
            self.graph = None

    def pass_through(self, frames):
        for n, frame in enumerate(frames):
            active = tuple(x for x in LAYERS if x["a"] <= n < x["b"])
            key = tuple(x["id"] for x in active)
            if key != self.now:
                yield from self.close()
                self.now = key
                if active:
                    self.build(active, n)
            if not active:
                yield frame
                continue
            self.main.push(restamp(frame, n))
            for feed, image in self.live:
                feed.push(restamp(image, n))
            yield from drain(self.graph)
        yield from self.close()


# --- Tiếng ---------------------------------------------------------------------------------------------------

def frame_of(data):
    frame = av.AudioFrame(format="s16", layout="stereo", samples=len(data) // 4, align=1)
    frame.sample_rate = RATE
    frame.planes[0].update(bytes(data))
    return frame


def heard(path, start, length):
    """Tiếng của file từ giây start, dạng s16 hai kênh. Rỗng nếu file không có tiếng."""
    data, skip = bytearray(), None
    with av.open(path) as c:
        if not c.streams.audio:
            return data
        stream = c.streams.audio[0]
        base = float((stream.start_time or 0) * stream.time_base) if not c.streams.video else 0.0
        if start > 1:
            c.seek(int((start + base - .5) * 1_000_000))
        to = av.AudioResampler(format="s16", layout="stereo", rate=RATE)
        need = math.ceil(length * RATE) * 4
        for frame in c.decode(stream):
            if skip is None:
                skip = nearest((start + base - (frame.time or 0)) * RATE) * 4
                if skip < 0:  # tiếng bắt đầu muộn hơn chỗ cắt
                    data.extend(bytes(-skip))
                    skip = 0
            for part in to.resample(frame):
                data.extend(bytes(part.planes[0])[:part.samples * 4])
            if len(data) >= skip + need:
                break
        skip = skip or 0
    return data[skip:skip + need]


def treated(data, samples, speed=1, volume=1, fade_in=0, fade_out=0):
    """Đổi tốc độ, âm lượng, to dần và nhỏ dần. Trả về đúng số mẫu yêu cầu."""
    if not data:
        return bytes(samples * 4)
    length = samples / RATE
    graph = Graph()
    first = graph.add_abuffer(format="s16", sample_rate=RATE, layout="stereo", time_base=Fraction(1, RATE))
    steps, left = [("aformat", "sample_fmts=fltp")], speed
    while left < .5:
        steps.append(("atempo", "0.5"))
        left /= .5
    if abs(left - 1) > 1e-6:
        steps.append(("atempo", f"{left:.6f}"))
    if volume != 1:
        steps.append(("volume", f"{volume:.4f}"))
    if volume > 1:
        steps.append(("alimiter", "limit=0.97:level=0"))
    if fade_in:
        steps.append(("afade", f"t=in:st=0:d={min(fade_in, length):.4f}"))
    if fade_out:
        steps.append(("afade", f"t=out:st={max(0, length - fade_out):.4f}:d={min(fade_out, length):.4f}"))
    chain(graph, first, *steps, ("aformat", f"sample_fmts=s16:channel_layouts=stereo:sample_rates={RATE}"), ("abuffersink", ""))
    graph.configure()
    out, at = bytearray(), 0
    for i in range(0, len(data) - len(data) % 4, BLOCK * 16):
        part = frame_of(data[i:min(i + BLOCK * 16, len(data) - len(data) % 4)])
        part.pts, part.time_base = at, Fraction(1, RATE)
        at += part.samples
        first.push(part)
        for frame in drain(graph):
            out.extend(bytes(frame.planes[0])[:frame.samples * 4])
    first.push(None)
    for frame in drain(graph):
        out.extend(bytes(frame.planes[0])[:frame.samples * 4])
    return bytes(out[:samples * 4]).ljust(samples * 4, b"\0")


def lanes(items, total):
    """Xếp các đoạn tiếng không chồng nhau vào chung một đường. items: (chỗ bắt đầu, dữ liệu)."""
    out = []
    for at, data in sorted(items, key=lambda x: x[0]):
        data = data[:max(0, total - at) * 4]
        lane = next((x for x in out if x[0] <= at), None)
        if lane is None:
            lane = [0, bytearray(total * 4)]
            out.append(lane)
        lane[1][at * 4:at * 4 + len(data)] = data
        lane[0] = at + len(data) // 4
    return [x[1] for x in out]


def soundtrack(frames):
    """Các khối tiếng cuối cùng, hoặc rỗng nếu không có tiếng nào."""
    total = nearest(frames / FPS * RATE)
    voices, music = [], []
    for n, c in enumerate(CLIPS):
        if c["kind"] != "video" or not c["volume"]:
            continue
        data = heard(c["path"], c["from"], c["to"] - c["from"])
        if not data:
            continue
        after = CLIPS[n + 1] if n + 1 < len(CLIPS) else None
        before = CLIPS[n - 1] if n else None
        joined = lambda a, b: a and b and not b["lap"] and a["kind"] == b["kind"] and a["path"] == b["path"] and abs(a["to"] - b["from"]) < .002 and a["speed"] == b["speed"]  # noqa: E731
        fades = (c["lap"] / FPS or (0 if joined(before, c) else .012), (after["lap"] / FPS if after else 0) or (0 if joined(c, after) else .012))
        voices.append((nearest(c["at"] / FPS * RATE), treated(data, nearest(c["n"] / FPS * RATE), c["speed"], c["volume"], *fades)))
    for s in SOUNDS:
        data = heard(s["path"], s["from"], s["length"])
        if data and s["volume"]:
            (music if s["duck"] else voices).append((nearest(s["start"] * RATE), treated(data, nearest(s["length"] * RATE), 1, s["volume"], s["fade_in"] or .012, s["fade_out"] or .012)))
    voices, music = lanes(voices, total), lanes(music, total)
    if not voices and not music:
        return
    graph = Graph()
    feeds = [(graph.add_abuffer(format="s16", sample_rate=RATE, layout="stereo", time_base=Fraction(1, RATE)), data) for data in voices + music]

    def bus(nodes):
        ready = [chain(graph, n, ("aformat", f"sample_fmts=fltp:sample_rates={RATE}:channel_layouts=stereo")) for n in nodes]
        if len(ready) == 1:
            return ready[0]
        mix = graph.add("amix", f"inputs={len(ready)}:normalize=0:dropout_transition=0")
        for i, node in enumerate(ready):
            node.link_to(mix, 0, i)
        return mix

    speech, song = [bus([f for f, _ in part]) if part else None for part in (feeds[:len(voices)], feeds[len(voices):])]
    if speech and song:
        fork, duck, mix = graph.add("asplit"), graph.add("sidechaincompress", "threshold=0.02:ratio=6:attack=40:release=500"), graph.add("amix", "inputs=2:normalize=0")
        speech.link_to(fork)
        song.link_to(duck, 0, 0)
        fork.link_to(duck, 1, 1)
        fork.link_to(mix, 0, 0)
        duck.link_to(mix, 0, 1)
        last = mix
    else:
        last = speech or song
    chain(graph, last, ("alimiter", "limit=0.97:level=0"), ("aformat", f"sample_fmts=fltp:sample_rates={RATE}:channel_layouts=stereo"), ("abuffersink", ""))
    graph.configure()
    for at in range(0, total, BLOCK * 8):
        for node, data in feeds:
            part = frame_of(data[at * 4:min(at + BLOCK * 8, total) * 4])
            part.pts, part.time_base = at, Fraction(1, RATE)
            node.push(part)
        yield from drain(graph)
    for node, _ in feeds:
        node.push(None)
    yield from drain(graph)


# --- Ghi file ------------------------------------------------------------------------------------------------

frames = plan()
with av.open(sys.argv[2], "w", format="mp4", options={"movflags": "+faststart", "max_interleave_delta": "0"}) as out:
    picture = out.add_stream("libx264", rate=FPS, options={"crf": "18", "preset": "veryfast"})
    picture.width, picture.height, picture.pix_fmt = W, H, "yuv420p"
    for name, value in (("colorspace", 1), ("color_primaries", 1), ("color_trc", 1), ("color_range", 1)):
        setattr(picture.codec_context, name, value)
    sound, fifo, sent = None, av.AudioFifo(), 0
    for part in soundtrack(frames):
        if sound is None:
            sound = out.add_stream("aac", rate=RATE, options={"b": "192000"})
            sound.layout = "stereo"
        part.pts = None
        fifo.write(part)
    print("0.05", flush=True)
    done = 0
    for frame in Overlays().pass_through(film()):
        ready = restamp(frame, done)
        ready.pict_type = 0
        out.mux(picture.encode(ready))
        done += 1
        if done % 12 == 0:
            print(f"{.05 + .93 * done / frames:.3f}", flush=True)
    if done != frames:
        raise ValueError(f"Thiếu hình: {done}/{frames}")
    out.mux(picture.encode(None))
    if sound is not None:
        while (block := fifo.read(BLOCK, partial=True)) is not None:
            block.pts, block.time_base = sent, Fraction(1, RATE)
            sent += block.samples
            out.mux(sound.encode(block))
        out.mux(sound.encode(None))
print("1", flush=True)
