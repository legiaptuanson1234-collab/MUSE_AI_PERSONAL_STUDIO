"""Ghép nhiều MP4 thành một, theo đúng thứ tự. Khung hình lấy theo video đầu, đoạn không có tiếng thì để im lặng.

Chạy bằng Python có PyAV, giống inspect_video.py. Không dùng GPU, không gọi mạng.
Cách dùng: python -I join_video.py ket_qua.mp4 mot.mp4 hai.mp4 ...
"""
import sys
from fractions import Fraction

import av

RATE, TICKS = 48000, 90000
target, sources = sys.argv[1], sys.argv[2:]

with av.open(target, "w", format="mp4", options={"movflags": "+faststart", "max_interleave_delta": "0"}) as out:
    with av.open(sources[0]) as first:
        s = first.streams.video[0]
        width, height, rate = s.codec_context.width // 2 * 2, s.codec_context.height // 2 * 2, s.average_rate or Fraction(24)
    picture = out.add_stream("libx264", rate=rate, options={"crf": "18", "preset": "veryfast"})
    picture.width, picture.height, picture.pix_fmt = width, height, "yuv420p"
    picture.time_base = picture.codec_context.time_base = Fraction(1, TICKS)
    sound = out.add_stream("aac", rate=RATE)
    sound.layout = "stereo"
    fifo, sent, last = av.AudioFifo(), 0, -1

    def push(frame):
        """Bộ nén AAC cần từng khối đều nhau."""
        global sent
        if frame is not None:
            frame.pts = None
            fifo.write(frame)
        while (block := fifo.read(1024, partial=frame is None)) is not None:
            block.pts, block.time_base = sent, Fraction(1, RATE)
            sent += block.samples
            out.mux(sound.encode(block))

    def silence(samples):
        while samples > 0:
            frame = av.AudioFrame(format="fltp", layout="stereo", samples=min(samples, 1024))
            frame.sample_rate = RATE
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            push(frame)
            samples -= frame.samples

    offset = 0.0  # giây
    for source in sources:
        end = offset
        with av.open(source) as c:
            begin = None
            for frame in c.decode(c.streams.video[0]):
                at = frame.time or 0.0
                begin = at if begin is None else begin
                shown = frame.reformat(width=width, height=height, format="yuv420p")
                shown.pts, shown.time_base = max(last + 1, round((offset + at - begin) * TICKS)), Fraction(1, TICKS)
                shown.pict_type = 0
                last = shown.pts
                end = offset + at - begin + float(1 / rate)
                out.mux(picture.encode(shown))
        limit, have = round(end * RATE), sent + fifo.samples
        with av.open(source) as c:
            if c.streams.audio:
                resampler = av.AudioResampler(format="fltp", layout="stereo", rate=RATE)
                for frame in [*c.decode(c.streams.audio[0]), None]:
                    for part in resampler.resample(frame):
                        if have < limit:  # tiếng dài hơn hình thì cắt, để đoạn sau không bị lệch
                            have += part.samples
                            push(part)
        silence(limit - have)
        offset = max(limit, have) / RATE
    push(None)
    out.mux(picture.encode(None))
    out.mux(sound.encode(None))
