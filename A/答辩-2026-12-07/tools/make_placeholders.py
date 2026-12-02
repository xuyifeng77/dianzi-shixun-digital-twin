# -*- coding: utf-8 -*-
"""生成答辩 PPT 的「实物图占位」PNG。

用途：终期答辩 PPT 里所有待补的实物照片/截图位，先放一张带说明的占位图；
      现场照片到位后，在 PowerPoint / WPS 里「右键 → 更改图片」直接替换即可，
      位置、裁切都不用手工重排。

画布 900×560：放进 16:9 页面左/右半栏（约 5.8 in 宽）时，标题字约合 26 pt，
远看也读得清。字少、字大是刻意的——占位图不是内容，只是标记。

用法：python tools/make_placeholders.py
输出：figures/ph-*.png
"""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "figures")

W, H = 900, 560
BG = (247, 249, 252)
BORDER = (176, 186, 201)
ACCENT = (44, 111, 181)
TITLE = (27, 36, 54)
HINT = (107, 118, 136)

FONT_TITLE = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_TEXT = r"C:\Windows\Fonts\msyh.ttc"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _dashed_rect(draw: ImageDraw.ImageDraw, box, color, width=3, dash=18, gap=12):
    x0, y0, x1, y1 = box
    for x in range(x0, x1, dash + gap):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=color, width=width)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=color, width=width)
    for y in range(y0, y1, dash + gap):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=color, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=color, width=width)


def _center(draw: ImageDraw.ImageDraw, text: str, y: int, font, fill) -> None:
    w = draw.textlength(text, font=font)
    draw.text(((W - w) / 2, y), text, font=font, fill=fill)


def make(name: str, title: str, sub: str, hint: str = "") -> str:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    _dashed_rect(d, (14, 14, W - 14, H - 14), BORDER)

    f_label = _font(FONT_TEXT, 26)
    f_title = _font(FONT_TITLE, 52)
    f_sub = _font(FONT_TEXT, 30)
    f_hint = _font(FONT_TEXT, 24)

    _center(d, "【 待补实物图 】", 118, f_label, ACCENT)

    lines = [title[i:i + 12] for i in range(0, len(title), 12)]
    y = 170
    for ln in lines:
        _center(d, ln, y, f_title, TITLE)
        y += 70

    if sub:
        _center(d, sub, y + 16, f_sub, HINT)
        y += 70
    if hint:
        _center(d, hint, y + 24, f_hint, HINT)

    path = os.path.join(OUT, name)
    img.save(path, "PNG", optimize=True)
    return path


PLACEHOLDERS = [
    ("ph-duo.png", "两块 Duo 与摄像头", "milky-a / milky-b 同框", "拍摄：正面露出两块板与镜头"),
    ("ph-uno.png", "UNO 执行层实拍", "继电器 / 干簧管 / 蜂鸣器", "拍摄：接线走向对得上契约 2"),
    ("ph-bench.png", "实验台全景", "两节点 + 网关 + PC", "拍摄：广角一张，看出边缘在现场"),
    ("ph-rtsp.png", "双路 RTSP 同屏截图", "两板各 1 h 稳定压测", "截图：带时间戳与帧率"),
    ("ph-dash.png", "看板 live 页截图", "/api/state 与事件表", "截图：全屏，保留地址栏证书"),
    ("ph-video.png", "演示视频入口", "60 s 现场实录", "替换：贴二维码或视频链接"),
]


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    for name, title, sub, hint in PLACEHOLDERS:
        print(make(name, title, sub, hint))


if __name__ == "__main__":
    main()
