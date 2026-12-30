"""Tạo video mẫu cho MockProvider (chỉ dùng khi phát triển, Studio không cần file này).

Chạy bằng một Python khác đã có sẵn numpy, Pillow và PyAV. Ba gói này KHÔNG nằm trong
.venv của dự án:

    python make_samples.py <thư mục đầu ra> [tỷ lệ]
"""
import subprocess
import sys
from pathlib import Path

SIZES = {
    "16x9": (1280, 720),
    "9x16": (720, 1280),
    "1x1": (720, 720),
    "4x3": (960, 720),
    "3x4": (720, 960),
}
DURATIONS = (5, 8, 10, 15)
FPS = 24


def render(ratio: str, out: Path) -> None:
    from fractions import Fraction

    import av
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont

    w, h = SIZES[ratio]
    big = ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 34)
    small = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)

    outputs = []
    for sec in DURATIONS:
        box = av.open(str(out / f"sample_{ratio}_{sec}s.mp4"), "w",
                      options={"movflags": "+faststart"})
        st = box.add_stream("libx264", rate=FPS)
        st.width, st.height, st.pix_fmt = w, h, "yuv420p"
        st.time_base = Fraction(1, FPS)
        st.options = {"crf": "25", "preset": "veryfast"}
        outputs.append((sec, box, st))

    # Nền tính ở 1/4 độ phân giải rồi phóng to: đủ mịn vì chỉ là gradient.
    sw, sh = w // 4, h // 4
    x = np.linspace(-w / h, w / h, sw)[None, :]
    y = np.linspace(-1, 1, sh)[:, None]
    top = np.array([12, 16, 34.0])
    low = np.array([196, 104, 62.0])
    sea = np.array([10, 18, 32.0])
    horizon = 0.25

    for i in range(max(DURATIONS) * FPS):
        t = i / FPS
        sun_y = horizon - 0.08 - 0.30 * (0.5 - 0.5 * np.cos(t * 2 * np.pi / 15))
        k = np.clip((y + 1) / (1 + horizon), 0, 1)[..., None] ** 1.8
        img = top * (1 - k) + low * k + np.zeros((sh, sw, 1))
        d = np.sqrt(x ** 2 + (y - sun_y) ** 2)
        img = img + np.exp(-(d / 0.42) ** 2)[..., None] * np.array([90, 62, 30.0])
        disc = np.clip((0.17 - d) * 60, 0, 1)[..., None]
        img = img * (1 - disc) + np.array([255, 226, 170.0]) * disc
        depth = np.clip((y - horizon) / (1 - horizon), 0, 1)
        wave = np.sin(26 / (depth + 0.12) + t * 2.4 + 3 * np.sin(x * 2 + t * 0.6))
        glow = np.exp(-(x / (0.12 + depth * 0.5)) ** 2) * (0.55 + 0.45 * wave)
        water = sea + glow[..., None] * np.array([190, 118, 66.0]) * (1 - 0.5 * depth[..., None])
        mask = (y > horizon)[..., None]
        img = np.where(mask, water, img)

        frame = Image.fromarray(np.clip(img, 0, 255).astype("uint8")).resize((w, h), Image.BICUBIC)
        draw = ImageDraw.Draw(frame)
        draw.text((36, 30), "VIDEO MẪU · DEMO", font=big, fill=(255, 244, 222))
        draw.text((36, 74), "Không phải kết quả AI", font=small, fill=(226, 214, 196))
        draw.text((36, h - 58), f"{ratio.replace('x', ':')}   {t:05.2f}s", font=small, fill=(226, 214, 196))
        rgb = np.asarray(frame)
        for sec, box, st in outputs:
            if t < sec:
                vf = av.VideoFrame.from_ndarray(rgb, format="rgb24")
                vf.pts, vf.time_base = i, Fraction(1, FPS)
                box.mux(st.encode(vf))

    for _, box, st in outputs:
        box.mux(st.encode())
        box.close()


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) > 2:
        render(sys.argv[2], target)
    else:
        jobs = [subprocess.Popen([sys.executable, "-I", __file__, str(target), r]) for r in SIZES]
        sys.exit(max(p.wait() for p in jobs))
