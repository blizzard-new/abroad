"""The facts at the top of a school page stay readable however long the official text is."""
from urllib.parse import quote

import pytest
from playwright.sync_api import expect

HOME, HOST = "淡江大學", "立命館大學 Ritsumeikan University"

# Characters that fit on a line, and the empty part at the end of each row, for every fact on the card.
MEASURE = """card => {
  const box = card.getBoundingClientRect(), cells = [...card.children].map(cell => {
    const text = cell.querySelector('ul, strong'), size = parseFloat(getComputedStyle(text).fontSize), r = cell.getBoundingClientRect();
    return {label: cell.querySelector('span').textContent, chars: text.clientWidth / size || text.getBoundingClientRect().width / size,
      lines: Math.round(text.getBoundingClientRect().height / parseFloat(getComputedStyle(text).lineHeight)), top: Math.round(r.top), right: r.right};
  });
  const rows = Object.values(Object.groupBy(cells, cell => cell.top));
  return {cells, gaps: rows.map(row => box.right - Math.max(...row.map(cell => cell.right))), sideways: document.documentElement.scrollWidth - innerWidth};
}"""


@pytest.mark.parametrize("width", [390, 820, 1024, 1366])
def test_long_facts_get_room_and_rows_have_no_holes(page, live_server, width):
    page.set_viewport_size({"width": width, "height": 900})
    page.add_init_script(f"localStorage.setItem('exchange-guide-home-school', '{HOME}')")
    page.goto(live_server.base_url + "/?school=" + quote(HOME) + "#school=" + quote(HOST))
    card = page.locator("#school-detail-primary-facts")
    expect(card).to_contain_text("JLPT N1或EJU", timeout=30000)
    expect(card.locator("> div")).to_have_count(6)
    result = card.evaluate(MEASURE)
    for cell in result["cells"]:
        assert cell["lines"] <= 2 or cell["chars"] >= 18, cell
    assert max(result["gaps"]) <= 2, result["gaps"]
    assert result["sideways"] <= 0
