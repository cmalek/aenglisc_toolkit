"""Render the README logo + Junicode wordmark lockups into ``.github/``."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
LOGO = Image.open(ROOT / "assets/logo.png")
FONT = ROOT / "assets/Junicode-Regular.ttf"
VARIANTS = {  # file stem: (title colour, tagline colour)
    "aenglisc-toolkit": ((43, 29, 18), (120, 98, 76)),
    "aenglisc-toolkit-inverse": ((244, 232, 208), (190, 172, 146)),
}
LOGO_PX, GAP, PAD = 300, 48, 24
TITLE, TAGLINE = "Ænglisc Toolkit", "A workbench for translating Old English"


def render(stem: str, title_rgb: tuple, tag_rgb: tuple) -> None:
    title_font = ImageFont.truetype(str(FONT), 132)
    tag_font = ImageFont.truetype(str(FONT), 42)
    tw = int(title_font.getlength(TITLE))
    gw = int(tag_font.getlength(TAGLINE))
    width = PAD * 2 + LOGO_PX + GAP + max(tw, gw)
    img = Image.new("RGBA", (width, LOGO_PX + PAD * 2), (0, 0, 0, 0))
    img.paste(LOGO.resize((LOGO_PX, LOGO_PX), Image.LANCZOS), (PAD, PAD))
    d = ImageDraw.Draw(img)
    x = PAD + LOGO_PX + GAP
    mid = img.height // 2
    d.text((x, mid - 20), TITLE, font=title_font, fill=title_rgb, anchor="ls")
    d.text((x + 4, mid + 50), TAGLINE, font=tag_font, fill=tag_rgb, anchor="ls")
    img.save(ROOT / ".github" / f"{stem}.png", optimize=True)


for stem, (title_rgb, tag_rgb) in VARIANTS.items():
    render(stem, title_rgb, tag_rgb)
