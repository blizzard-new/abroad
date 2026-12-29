"""Every school in the picker has a colour of its own that its white initials can be read on."""
from __future__ import annotations

import re
from itertools import combinations

from bs4 import BeautifulSoup

from exchange_info.api import STATIC_DIR

HTML = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
SCRIPT = (STATIC_DIR / "app.js").read_text(encoding="utf-8")


def _tints() -> dict[str, str]:
    options = BeautifulSoup(HTML, "html.parser").select("button.school-option[data-home-school]")
    return {o["data-home-school"]: re.search(r"--school-tint:\s*(#[0-9a-f]{6})", o["style"]).group(1) for o in options}


def _channels(colour: str) -> list[float]:
    values = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in values]


def _oklab(colour: str) -> tuple[float, float, float]:
    r, g, b = _channels(colour)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _apart(a: str, b: str) -> float:
    return 100 * sum((x - y) ** 2 for x, y in zip(_oklab(a), _oklab(b))) ** 0.5


def test_all_eighty_schools_have_different_colours() -> None:
    tints = _tints()
    assert len(tints) == 80
    assert len(set(tints.values())) == 80
    closest = min(combinations(tints.items(), 2), key=lambda pair: _apart(pair[0][1], pair[1][1]))
    assert _apart(closest[0][1], closest[1][1]) >= 3, closest


def test_schools_next_to_each_other_in_the_list_never_look_alike() -> None:
    names = list(_tints().items())
    for (first, a), (second, b) in zip(names, names[1:]):
        assert _apart(a, b) >= 12, (first, second)


def test_the_initials_can_be_read_on_every_colour() -> None:
    for school, tint in _tints().items():
        r, g, b = _channels(tint)
        contrast = 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)
        assert contrast >= 4.5, (school, tint, round(contrast, 2))


def test_the_script_and_the_page_agree_on_each_colour() -> None:
    table = SCRIPT.split("const SCHOOL_BADGES", 1)[1].split("};", 1)[0]
    for school, tint in _tints().items():
        line = next((row for row in table.splitlines() if school in row), "")
        assert tint in line.lower(), (school, tint, line.strip()[:120])
