from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1350
BG_COLOR = (250, 248, 242)
INK = (24, 31, 43)
PANEL = (238, 234, 224)
ACCENT = (255, 91, 67)
BLUE = (54, 105, 235)
MUTED = (91, 99, 112)
WHITE = (255, 255, 255)


def load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        candidates = (
            ["DejaVuSansMono-Bold.ttf", "consolab.ttf"]
            if bold
            else ["DejaVuSansMono.ttf", "consola.ttf"]
        )
    elif bold:
        candidates = [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "arialbd.ttf",
            "DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "arial.ttf",
            "DejaVuSans.ttf",
        ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    bounds = draw.textbbox((0, 0), text, font=font)
    return bounds[2] - bounds[0]


def _wrap_pixels(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    lines = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and _text_width(draw, candidate, font) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def _draw_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    xy: tuple[int, int],
    font: ImageFont.ImageFont,
    fill: tuple[int, int, int],
    max_width: int,
    line_height: int,
    max_lines: int,
) -> int:
    lines = _wrap_pixels(draw, text, font, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(" .") + "..."
    x, y = xy
    for line in lines:
        draw.text((x, y), line, fill=fill, font=font)
        y += line_height
    return y


def _draw_page_frame(
    draw: ImageDraw.ImageDraw,
    slide_num: int,
    total_slides: int,
    tag: str,
) -> None:
    label_font = load_font(22, bold=True, mono=True)
    counter_font = load_font(22, bold=True, mono=True)
    footer_font = load_font(20, bold=True, mono=True)
    label = " ".join(tag.upper().split())[:27] or "TECH BRIEF"
    draw.rounded_rectangle([64, 62, 64 + _text_width(draw, label, label_font) + 32, 112], radius=18, fill=INK)
    draw.text((80, 74), label, fill=WHITE, font=label_font)

    counter = f"{slide_num:02d} / {total_slides:02d}"
    draw.text((WIDTH - 64 - _text_width(draw, counter, counter_font), 76), counter, fill=INK, font=counter_font)

    draw.line([(64, 1240), (WIDTH - 64, 1240)], fill=PANEL, width=5)
    progress_width = int((WIDTH - 128) * slide_num / total_slides)
    draw.line([(64, 1240), (64 + progress_width, 1240)], fill=ACCENT, width=7)
    footer = "MORE IN THIS POST" if slide_num < total_slides else "SAVE THE TAKEAWAY"
    draw.text((64, 1264), footer, fill=MUTED, font=footer_font)
    draw.text(
        (WIDTH - 64 - _text_width(draw, "5-SECOND TECH", footer_font), 1264),
        "5-SECOND TECH",
        fill=BLUE,
        font=footer_font,
    )


def _draw_cover(
    draw: ImageDraw.ImageDraw,
    carousel_data: dict,
    total_slides: int,
    tag: str,
) -> None:
    _draw_page_frame(draw, 1, total_slides, tag)
    draw.ellipse([820, 185, 1040, 405], fill=ACCENT)
    draw.rounded_rectangle([64, 205, 292, 256], radius=14, fill=BLUE)
    draw.text((82, 217), "THE QUICK READ", fill=WHITE, font=load_font(21, True, True))

    title = carousel_data["cover_title"].strip()
    font_size = 92
    while font_size > 58:
        font = load_font(font_size, bold=True)
        if len(_wrap_pixels(draw, title, font, 850)) <= 4:
            break
        font_size -= 4
    y = _draw_wrapped(
        draw, title, (64, 330), font, INK, 850, int(font_size * 1.12), 4
    )

    subtitle = carousel_data["cover_subtitle"].strip()
    panel_top = max(790, min(y + 62, 905))
    draw.rounded_rectangle([64, panel_top, WIDTH - 64, panel_top + 228], radius=30, fill=INK)
    draw.text((98, panel_top + 30), "WHY IT MATTERS", fill=(255, 159, 136), font=load_font(22, True, True))
    _draw_wrapped(
        draw,
        subtitle,
        (98, panel_top + 78),
        load_font(36, bold=True),
        WHITE,
        812,
        48,
        3,
    )


def _draw_content(
    draw: ImageDraw.ImageDraw,
    slide: dict,
    slide_num: int,
    total_slides: int,
    tag: str,
) -> None:
    _draw_page_frame(draw, slide_num, total_slides, tag)
    draw.ellipse([810, 160, 1070, 420], fill=(255, 235, 224))
    number = f"{slide_num:02d}"
    draw.text((64, 160), number, fill=ACCENT, font=load_font(108, bold=True, mono=True))

    heading_y = 340
    heading = slide["heading"].strip()
    heading_font = load_font(58, bold=True)
    heading_bottom = _draw_wrapped(
        draw, heading, (64, heading_y), heading_font, INK, 910, 68, 3
    )

    body = slide["body"].strip()
    body_top = max(heading_bottom + 36, 555)
    body_bottom = _draw_wrapped(
        draw, body, (64, body_top), load_font(37), MUTED, 900, 52, 6
    )

    callout = slide.get("callout", "").strip()
    if callout:
        box_top = min(max(body_bottom + 46, 890), 1000)
        draw.rounded_rectangle([64, box_top, WIDTH - 64, box_top + 210], radius=28, fill=BLUE)
        label = "TRY THIS" if slide.get("slide_type") == "code_tip" else "THE TAKEAWAY"
        draw.text((96, box_top + 26), label, fill=(211, 224, 255), font=load_font(21, True, True))
        _draw_wrapped(
            draw,
            callout,
            (96, box_top + 68),
            load_font(33, bold=True),
            WHITE,
            820,
            43,
            3,
        )


def _draw_summary(
    draw: ImageDraw.ImageDraw,
    carousel_data: dict,
    total_slides: int,
    tag: str,
) -> None:
    _draw_page_frame(draw, total_slides, total_slides, tag)
    draw.rounded_rectangle([64, 190, 1016, 1095], radius=38, fill=INK)
    draw.text((104, 238), "THE TAKEAWAY", fill=(255, 159, 136), font=load_font(23, True, True))
    takeaway_bottom = _draw_wrapped(
        draw,
        carousel_data["closing_takeaway"].strip(),
        (104, 305),
        load_font(54, bold=True),
        WHITE,
        850,
        65,
        6,
    )

    draw.line([(104, max(takeaway_bottom + 35, 715)), (976, max(takeaway_bottom + 35, 715))], fill=(68, 78, 96), width=3)
    question_top = max(takeaway_bottom + 75, 765)
    draw.text((104, question_top), "YOUR TURN", fill=(140, 174, 255), font=load_font(22, True, True))
    _draw_wrapped(
        draw,
        carousel_data["discussion_question"].strip(),
        (104, question_top + 50),
        load_font(35, bold=True),
        WHITE,
        850,
        48,
        4,
    )


def render_carousel(
    post_id: str,
    pillar_tag: str,
    carousel_data: dict,
    out_root: Path = Path("output_fb"),
) -> list[Path]:
    post_dir = out_root / post_id
    post_dir.mkdir(parents=True, exist_ok=True)

    slides_content = carousel_data["slides"]
    total_slides = len(slides_content) + 2
    generated_paths = []

    for slide_num in range(1, total_slides + 1):
        image = Image.new("RGB", (WIDTH, HEIGHT), BG_COLOR)
        draw = ImageDraw.Draw(image)
        if slide_num == 1:
            _draw_cover(draw, carousel_data, total_slides, pillar_tag)
        elif slide_num == total_slides:
            _draw_summary(draw, carousel_data, total_slides, pillar_tag)
        else:
            slide = slides_content[slide_num - 2]
            _draw_content(draw, slide, slide_num, total_slides, pillar_tag)
        path = post_dir / f"slide_{slide_num:02d}.png"
        image.save(path, "PNG")
        generated_paths.append(path)
    return generated_paths


def build_carousel_slides(carousel_data: dict, output_dir: str | Path) -> list[str]:
    """Render a Facebook photo bundle as a sequence of standalone editorial cards."""
    required = ("cover_title", "cover_subtitle", "slides", "closing_takeaway", "discussion_question")
    missing = [key for key in required if key not in carousel_data]
    if missing:
        raise ValueError(f"Carousel is missing required fields: {', '.join(missing)}")
    if not carousel_data["slides"]:
        raise ValueError("Carousel must contain at least one content slide")

    output_path = Path(output_dir)
    paths = render_carousel(
        post_id=output_path.name,
        pillar_tag=carousel_data.get("tag", carousel_data.get("pillar", "TECH BRIEF")),
        carousel_data=carousel_data,
        out_root=output_path.parent,
    )
    return [str(path) for path in paths]
