"""Generate a fictional half-court drill and timed events. No source footage."""

import subprocess

from PIL import Image, ImageDraw

plays = [
    ("Morgan", "Corner three", (835, 100)),
    ("Ellis", "Free throw", (480, 342)),
    ("Chen", "Left wing three", (175, 310)),
    ("Morgan", "Right side layup", (570, 185)),
    ("Chen", "Corner three", (118, 100)),
    ("Ellis", "Jump shot", (290, 230)),
]
with open("drill.csv", "w") as f:
    print("seconds,period,description", file=f)
    for i, (name, play, _) in enumerate(plays):
        print(f"{4 + i * 8},{1 + i // 3},{name} • {play}", file=f)
with subprocess.Popen(
    [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        "960x540",
        "-r",
        "12",
        "-i",
        "-",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-movflags",
        "+faststart",
        "drill.mp4",
    ],
    stdin=subprocess.PIPE,
) as out:
    for frame in range(48 * 12):
        i = frame // 96
        phase = frame % 96 / 12
        name, play, (x, y) = plays[i]
        im = Image.new("RGB", (960, 540), "#11232c")
        d = ImageDraw.Draw(im)
        white = "#bbd1cf"
        d.rectangle((55, 48, 905, 530), outline=white, width=3)
        d.rectangle((350, 48, 610, 342), fill="#20404a", outline=white, width=3)
        d.ellipse((395, 257, 565, 427), outline=white, width=2)
        d.arc((115, -260, 845, 470), 0, 180, white, 3)
        for side in [115, 845]:
            d.line((side, 48, side, 105), white, 3)
        d.line((440, 80, 520, 80), white, 3)
        d.ellipse((464, 90, 496, 122), outline="#ffa868", width=4)
        for j, (a, b) in enumerate([(x, y), (235, 150), (695, 200), (480, 460)]):
            d.ellipse(
                (a - 18, b - 18, a + 18, b + 18), fill="#bbf567" if not j else "#739196"
            )
            d.text((a, b), str(j + 1), anchor="mm", fill="#0d222a", font_size=18)
        u = min(1, max(0, (phase - 2) / 2))
        a, b = x + (480 - x) * u, y + (106 - y) * u
        r = 10 + 28 * u * (1 - u)
        d.ellipse(
            (a - r, b - r, a + r, b + r), fill="#ff784d", outline="white", width=2
        )
        d.text(
            (55, 11),
            f"Q{1 + i // 3}   0:{24 - int(frame / 12) % 24:02d}     /     {name.upper()}     {play.upper()}",
            font_size=21,
        )
        d.text((905, 11), "SYNTHETIC DRILL", anchor="rt", font_size=17, fill=white)
        out.stdin.write(im.tobytes())
    out.stdin.close()
    if out.wait():
        raise RuntimeError("FFmpeg failed")
