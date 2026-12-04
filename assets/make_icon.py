"""生成 assets/planimeter.ico 与 assets/planimeter_preview.png。

在项目根目录或任意位置运行均可，输出固定写入本脚本所在目录。
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent

S = 1024
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角背景
d.rounded_rectangle(
    (24, 24, S - 24, S - 24),
    radius=220,
    fill=(11, 17, 24, 255),
    outline=(44, 66, 87, 255),
    width=14,
)

P = (270, 760)   # 极点
E = (740, 620)   # 肘关节
T = (430, 300)   # 描迹针
W = (585, 460)   # 测轮

# 深色描边 + 亮色杆
d.line([P, E], fill=(36, 24, 12, 255), width=70)
d.line([E, T], fill=(7, 39, 43, 255), width=70)
d.line([P, E], fill=(255, 159, 69, 255), width=48)
d.line([E, T], fill=(62, 201, 214, 255), width=48)

# 测轮
wr = 86
d.ellipse(
    (W[0] - wr, W[1] - wr, W[0] + wr, W[1] + wr),
    fill=(32, 27, 10, 255),
    outline=(255, 209, 102, 255),
    width=16,
)
d.line(
    [(W[0] - wr + 18, W[1]), (W[0] + wr - 18, W[1])],
    fill=(255, 209, 102, 255),
    width=14,
)

# 肘关节
d.ellipse((E[0] - 34, E[1] - 34, E[0] + 34, E[1] + 34),
          fill=(16, 32, 43, 255), outline=(232, 244, 255, 255), width=12)

# 极点
d.ellipse((P[0] - 44, P[1] - 44, P[0] + 44, P[1] + 44),
          fill=(58, 36, 16, 255), outline=(255, 159, 69, 255), width=14)

# 描迹针
tr = 50
d.ellipse((T[0] - tr, T[1] - tr, T[0] + tr, T[1] + tr),
          outline=(255, 92, 138, 255), width=16)
d.line([(T[0] - 88, T[1]), (T[0] + 88, T[1])], fill=(255, 92, 138, 255), width=14)
d.line([(T[0], T[1] - 88), (T[0], T[1] + 88)], fill=(255, 92, 138, 255), width=14)

img.resize((256, 256), Image.LANCZOS).save(HERE / "planimeter_preview.png")
img.save(
    HERE / "planimeter.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(f"icon written to {HERE / 'planimeter.ico'}")
