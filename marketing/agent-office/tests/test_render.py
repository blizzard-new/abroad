"""Renders real media. Needs Chromium for Playwright (CHROMIUM_PATH if the bundled one is missing)."""

from io import BytesIO
import os
import re
import subprocess
from datetime import date

import pytest
from PIL import Image

from office.brand import BrandFacts, Briefing
from office.llm import OfflineWriter
from office.models import PlanItem, Scene, Slide, VideoScript
from office.offline_bank import TOPICS
from office.render.renderer import (
    STATIC_JPEG_QUALITY,
    STATIC_JPEG_SUBSAMPLING,
    STATIC_SCALE,
    TEMPLATES,
    Renderer,
    _save_supersampled_jpeg,
    ffmpeg_exe,
)


def chromium_available() -> bool:
    if os.environ.get("CHROMIUM_PATH"):
        return os.path.exists(os.environ["CHROMIUM_PATH"])
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return os.path.exists(p.chromium.executable_path)
    except Exception:
        return False


needs_chromium = pytest.mark.skipif(not chromium_available(), reason="needs Chromium")
FACTS = BrandFacts(university_count=33, partner_count=5730, universities=(), site_url="https://app.uniway-tw.com", source="test")


def _jpeg_sampling_factors(jpeg_bytes: bytes) -> list[int]:
    """Read component H/V sampling factors from the JPEG SOF0/SOF2 frame header (0x11 for all 3 = 4:4:4)."""
    i = 2
    while i + 4 < len(jpeg_bytes):
        if jpeg_bytes[i] != 0xFF:
            break
        marker = jpeg_bytes[i + 1]
        if marker in (0xC0, 0xC2):  # SOF0 / SOF2
            components = jpeg_bytes[i + 9]
            return [jpeg_bytes[i + 10 + k * 3 + 1] for k in range(components)]
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7):
            i += 2
            continue
        length = int.from_bytes(jpeg_bytes[i + 2 : i + 4], "big")
        i += 2 + length
    raise AssertionError("No SOF frame header found in JPEG")


def test_templates_remove_synthetic_text_stroke_and_enable_crisp_font_smoothing():
    for name in ("carousel.html", "video.html"):
        html = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "-webkit-text-stroke" not in html, f"{name} still applies synthetic text stroke"
        assert "-webkit-font-smoothing: antialiased" in html
        assert "text-rendering: geometricPrecision" in html
        assert "font-weight: 700" in html and "--coral" in html


def test_save_supersampled_jpeg_downsamples_2x_png_to_444_jpeg(tmp_path):
    assert STATIC_SCALE == 2 and STATIC_JPEG_QUALITY == 96 and STATIC_JPEG_SUBSAMPLING == 0
    src = Image.new("RGBA", (2160, 2700), (16, 41, 74, 255))
    buf = BytesIO()
    src.save(buf, format="PNG")

    out = _save_supersampled_jpeg(buf.getvalue(), tmp_path / "card.jpg", (1080, 1350))
    raw = out.read_bytes()
    assert raw[:2] == b"\xff\xd8"
    with Image.open(out) as rendered:
        assert rendered.format == "JPEG" and rendered.size == (1080, 1350)
    assert _jpeg_sampling_factors(raw) == [0x11, 0x11, 0x11]  # 4:4:4 chroma subsampling=0


@needs_chromium
def test_carousel_story_and_short_video(settings, tmp_path):
    briefing = Briefing(day=date(2026, 10, 23), facts=FACTS)
    item = PlanItem(channel="instagram", format="reel", pillar="reach", angle="pain", topic=TOPICS[2].title, brief=TOPICS[2].key)
    writer, renderer = OfflineWriter(), Renderer(settings)

    slides = renderer.carousel(writer.carousel(item, briefing), tmp_path / "carousel")
    assert len(slides) == 6 and all(p.read_bytes()[:2] == b"\xff\xd8" for p in slides)  # JPEG, which Instagram requires
    for slide_path in slides:
        with Image.open(slide_path) as img:
            assert img.size == (1080, 1350)
        assert _jpeg_sampling_factors(slide_path.read_bytes()) == [0x11, 0x11, 0x11]

    story = renderer.story(writer.carousel(item, briefing).slides[0], tmp_path / "story.jpg")
    assert story.stat().st_size > 10_000
    with Image.open(story) as img:
        assert img.size == (1080, 1920)
    assert _jpeg_sampling_factors(story.read_bytes()) == [0x11, 0x11, 0x11]

    card = renderer.card(writer.carousel(item, briefing).slides[0], tmp_path / "threads.jpg")  # the picture for a Threads post
    assert card.read_bytes()[:2] == b"\xff\xd8" and card.stat().st_size > 10_000
    with Image.open(card) as img:
        assert img.size == (1080, 1350)
    assert _jpeg_sampling_factors(card.read_bytes()) == [0x11, 0x11, 0x11]

    result = renderer.video(writer.video(item, briefing, "short"), tmp_path / "reel.mp4", fps=2)
    # ffmpeg with only an input prints the streams it found (and exits 1 because there is no output).
    streams = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(result["path"])], capture_output=True, text=True).stderr
    assert re.search(r"Video: h264 .*1080x1920", streams) and "yuv420p" in streams and "Audio: aac" in streams
    assert result["poster"].is_file()
    with Image.open(result["poster"]) as poster_img:
        assert poster_img.size == (1080, 1920)
    assert _jpeg_sampling_factors(result["poster"].read_bytes()) == [0x11, 0x11, 0x11]


@needs_chromium
def test_hd_font_styles_2x_scale_and_lossless_png_video_pipe(settings, tmp_path, monkeypatch):
    renderer = Renderer(settings)
    with renderer._page(1080, 1350) as page:
        assert page.evaluate("window.devicePixelRatio") == 2
        page.goto("https://render.office/template/carousel.html", wait_until="load")
        cover = Slide(kind="cover", title="選交換學校別只看排名", body="先看語言門檻與名額")
        page.evaluate(
            "(args) => window.renderSlide(args)",
            {"slide": cover.model_dump(), "index": 0, "total": 1, "site": "app.uniway-tw.com", "story": False, "art": None},
        )
        assert page.locator("h1").evaluate("(el) => getComputedStyle(el).webkitTextStrokeWidth") == "0px"
        assert page.locator("h1").evaluate("(el) => getComputedStyle(el).fontWeight") == "700"

    ffmpeg_cmds: list[list[str]] = []
    real_popen = subprocess.Popen

    def spy_popen(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and cmd and "ffmpeg" in str(cmd[0]).lower():
            ffmpeg_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", spy_popen)
    script = VideoScript(
        title="選校重點",
        caption="c",
        hashtags=[],
        youtube_title="選交換學校別只看排名 #Shorts",
        youtube_description="d",
        scenes=[Scene(kind="hook", heading="選交換學校\n別只看排名", lines=["先看這 3 個條件"], seconds=1.0, emphasis=["別只看排名"])],
    )
    out = renderer.video(script, tmp_path / "short.mp4", orientation="portrait", fps=2)
    assert out["path"].is_file() and out["poster"].is_file()
    assert ffmpeg_cmds, "expected ffmpeg invocation"
    cmd = ffmpeg_cmds[0]
    assert "-c:v" in cmd and cmd[cmd.index("-c:v") + 1] == "png"
    assert "mjpeg" not in cmd
    assert "yuv420p" in cmd


@needs_chromium
def test_the_mascot_always_has_its_eyes(settings, tmp_path):
    """suitcase.webp is the body only (the website draws the eyes), so every use of it must carry the face."""
    renderer = Renderer(settings)
    briefing = Briefing(day=date(2026, 10, 23), facts=FACTS)
    item = PlanItem(channel="instagram", format="carousel", pillar="value", angle="list", topic=TOPICS[2].title, brief=TOPICS[2].key)
    slides = OfflineWriter().carousel(item, briefing).slides
    with renderer._page(1080, 1920) as page:
        page.goto("https://render.office/template/carousel.html", wait_until="load")
        for story in (False, True):
            for index, slide in enumerate(slides):  # the cover, the points (the mascot peeks in on every other one) and the last slide
                page.evaluate("(args) => window.renderSlide(args)",
                              {"slide": slide.model_dump(), "index": index, "total": len(slides), "site": "app.uniway-tw.com", "story": story and index == 0, "art": None})
                bodies = page.locator('img[src$="suitcase.webp"]')
                for i in range(bodies.count()):
                    face = bodies.nth(i).locator("xpath=..")
                    assert "mascot-face" in face.get_attribute("class"), f"slide {index + 1}: a mascot without a face"
                    assert face.locator(".eye").count() == 2 and face.locator(".cheek").count() == 2
                    box = face.locator(".eye").first.bounding_box()
                    assert box and box["width"] > 5 and box["height"] > 5  # actually drawn, not collapsed
        page.goto("https://render.office/template/video.html", wait_until="load")
        page.evaluate("([s, o]) => window.setup(s, o)", [OfflineWriter().video(item, briefing, "short").model_dump(), "portrait"])
        page.evaluate("(t) => window.render(t)", 1.4)
        mascot = page.locator("#mascot .mascot-face")
        assert mascot.count() == 1 and mascot.locator(".eye").count() == 2
        open_eye = mascot.locator(".eye").first.bounding_box()
        page.evaluate("(t) => window.render(t)", 2.48)  # in the middle of a blink
        shut_eye = mascot.locator(".eye").first.evaluate("(el) => getComputedStyle(el, '::before').transform")
        assert open_eye["height"] > 5 and shut_eye.startswith("matrix(1, 0, 0, 0.")  # the eye is squashed flat while it blinks
