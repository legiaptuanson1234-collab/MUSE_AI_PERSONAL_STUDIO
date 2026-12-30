"""Giải mã toàn bộ một MP4 rồi in kết quả dạng JSON, và lưu ảnh đại diện nếu được yêu cầu.

Chạy bằng Python của ComfyUI vì nơi đó đã có sẵn PyAV. Không dùng GPU, không nạp torch.
Cách dùng: python -I inspect_video.py video.mp4 [thumbnail.jpg]
"""
import json
import math
import sys

import av

path, thumb = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None
out = {"video": None, "audio": None}
with av.open(path) as c:
    out["container"] = c.format.name
    out["duration"] = c.duration / 1_000_000 if c.duration else None
    if c.streams.video:
        s = c.streams.video[0]
        frames, first, middle = 0, None, None
        want = (s.frames or 48) // 4
        for frame in c.decode(s):
            if first is None:
                first = frame
            if frames == want:
                middle = frame
            frames += 1
        out["video"] = {"codec": s.codec_context.name, "width": s.codec_context.width, "height": s.codec_context.height,
                        "fps": round(float(s.average_rate), 3) if s.average_rate else None, "frames": frames,
                        "seconds": round(float(s.duration * s.time_base), 3) if s.duration else None}
        if thumb and frames:
            image = (middle or first).to_image()
            image.thumbnail((640, 640))
            image.save(thumb, "JPEG", quality=85)
if out["video"] is not None:
    with av.open(path) as c:
        if c.streams.audio:
            s = c.streams.audio[0]
            samples, peak = 0, 0.0
            resampler = av.AudioResampler(format="flt", layout="mono")
            for frame in c.decode(s):
                samples += frame.samples
                for part in resampler.resample(frame):
                    values = memoryview(bytes(part.planes[0])[:part.samples * 4]).cast("f")
                    peak = max(peak, max(map(abs, values), default=0.0))
            out["audio"] = {"codec": s.codec_context.name, "sample_rate": s.codec_context.sample_rate,
                            "channels": s.codec_context.layout.nb_channels, "samples": samples,
                            "seconds": round(samples / s.codec_context.sample_rate, 3) if s.codec_context.sample_rate else None,
                            "peak_db": round(20 * math.log10(peak), 1) if peak > 0 else None}
print(json.dumps(out))
