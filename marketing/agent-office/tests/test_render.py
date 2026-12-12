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
from office.models import CarouselDraft, PlanItem, Scene, Slide, VideoScript, VisualPlan, VisualSlide, VisualSpec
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


@needs_chromium
def test_cream_mist_theme_pixel_output_and_tools_queue_propagation(settings, tmp_path, monkeypatch):
    """theme='cream_mist' renders bright Morandi 4:4:4 JPEGs for carousel + auto-queued IG story, while default stays navy."""
    from office import tools as tools_mod

    slides = [
        Slide(kind="cover", title="選交換學校別只看排名", body="先對照這 4 個條件，少走一半彎路"),
        Slide(kind="point", title="先確認母校合作名單與名額", body="各校名額每年不同，以各校官方公告為準"),
        Slide(kind="point", title="申請前必做的三步驟", body="先查母校合作校；再核對語言門檻；最後算生活預算"),
        Slide(kind="point", title="托福與雅思怎麼選", body="托福歐美普遍接受；雅思考場與梯次彈性高"),
        Slide(kind="point", title="一次查齊合作校資料", body="依母校篩選對應合作校與截止日，每筆附官方來源"),
        Slide(kind="cta", title="收藏起來慢慢對照", body="免費依母校篩選合作校｜連結在主頁"),
    ]
    navy_plan = VisualPlan(
        outline=[s.title for s in slides],
        spec=VisualSpec(),
        slides=[VisualSlide(layout="cover" if s.kind == "cover" else "cta" if s.kind == "cta" else "focus", title_lines=[s.title]) for s in slides],
    )
    cream_plan = VisualPlan(
        outline=[s.title for s in slides],
        spec=VisualSpec(theme="cream_mist"),
        slides=[
            VisualSlide(layout="cover", title_lines=["選交換學校", "別只看排名"], emphasis=["排名"]),
            VisualSlide(layout="focus", title_lines=["先確認母校", "合作名單與名額"], emphasis=["名額"]),
            VisualSlide(layout="steps", title_lines=["申請前必做的", "三步驟"], emphasis=["三步驟"],
                        items=["先查母校合作校", "再核對語言門檻", "最後算生活預算"]),
            VisualSlide(layout="compare", title_lines=["托福與雅思", "怎麼選"], emphasis=["怎麼選"],
                        items=["托福歐美普遍接受", "雅思考場與梯次彈性高"], labels=["托福", "雅思"]),
            VisualSlide(layout="stat", title_lines=["一次查齊", "合作校資料"], items=["71 校"]),
            VisualSlide(layout="cta", title_lines=["收藏起來", "慢慢對照"]),
        ],
    )

    renderer = Renderer(settings)
    navy_card = renderer.card(slides[0], tmp_path / "navy.jpg", plan=navy_plan)
    with Image.open(navy_card) as img:
        nr, ng, nb = img.getpixel((20, 20))
        assert (nr, ng, nb) < (70, 90, 120)

    monkeypatch.setenv("OFFICE_HOME", str(tmp_path / "tools_var"))
    monkeypatch.setenv("OFFICE_RENDER_MEDIA", "1")
    monkeypatch.setenv("OFFICE_DRY_RUN", "1")
    monkeypatch.setenv("OFFICE_IMAGES", "none")

    spec = {
        "channel": "instagram",
        "format": "carousel",
        "pillar": "value",
        "angle": "list",
        "publish_at": "2026-12-11 19:30",
        "title": "選交換學校別只看排名",
        "payload": {
            "slides": [s.model_dump() for s in slides],
            "caption": "選交換學校別只看排名，先核對母校合作校與門檻。連結在主頁",
            "hashtags": ["#交換學生", "#出國交換", "#UniWay"],
            "art_prompt": "",
        },
    }
    tool = tools_mod.Tools(plan=cream_plan, render=True)
    queued = tool.queue(spec, review_in={"approved": True, "issues": [], "notes": []}, art=None, no_art=True, parent_id=None, force=True)
    assert queued["ok"] is True and len(queued["also_queued"]) == 1

    carousel_draft = tool.store.draft(queued["draft_id"])
    story_draft = tool.store.draft(queued["also_queued"][0])
    assert carousel_draft["payload"]["visual_plan"]["spec"]["theme"] == "cream_mist"
    assert story_draft["channel"] == "instagram" and story_draft["format"] == "story"

    carousel_files = [tool.office.media_file(ref) for ref in carousel_draft["media"]["images"]]
    story_file = tool.office.media_file(story_draft["media"]["image"])
    assert len(carousel_files) == 6 and story_file.is_file()

    for path, expected_size in [*((p, (1080, 1350)) for p in carousel_files), (story_file, (1080, 1920))]:
        raw = path.read_bytes()
        assert raw[:2] == b"\xff\xd8"
        assert _jpeg_sampling_factors(raw) == [0x11, 0x11, 0x11]
        with Image.open(path) as img:
            assert img.size == expected_size
            r, g, b = img.getpixel((20, 20))
            assert r > 215 and g > 210 and b > 205, f"{path.name} expected light cream background, got {(r, g, b)}"
