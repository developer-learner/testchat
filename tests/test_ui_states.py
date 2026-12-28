"""Every on/off state stands out by eye, in every theme (AC-369, AC-370).

A class or attribute says a control is on; only its pixels say the user can see it.
A new switch carries aria-pressed, and the first test fails until it is listed here.
"""
import io

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import Page, expect

THEMES = 10
# switch to press: what it lights up
SWITCHES = {
    "think-toggle": "think-toggle",
    "web-toggle": "web-toggle",
    "folder-write": "folder-chip",
    "rain-toggle": "rain-toggle",
}
CHANGED = 6    # mean difference per colour channel, out of 255
STRONGER = 1.5  # on departs from its surroundings this many times more than off
ROW_CHANGED = 8


def _theme(page: Page) -> str:
    return page.evaluate("document.documentElement.getAttribute('data-theme')")


def _next_theme(page: Page) -> None:
    page.get_by_test_id("theme-toggle").click()


def _picture(page: Page, testid: str, margin: int = 6) -> Image.Image:
    box = page.get_by_test_id(testid).bounding_box()
    clip = {"x": box["x"] - margin, "y": box["y"] - margin,
            "width": box["width"] + 2 * margin, "height": box["height"] + 2 * margin}
    return Image.open(io.BytesIO(page.screenshot(clip=clip, animations="disabled"))).convert("RGB")


def _apart(one: Image.Image, two: Image.Image) -> float:
    return sum(ImageStat.Stat(ImageChops.difference(one, two)).mean) / 3


def _main_colour(picture: Image.Image) -> tuple:
    return max(picture.getcolors(picture.width * picture.height))[1]


def _strength(picture: Image.Image) -> float:
    """How far the control departs from what surrounds it."""
    around = _main_colour(picture.crop((0, 0, picture.width, 2)))
    return _apart(picture, Image.new("RGB", picture.size, around))


def _hide_rain(page: Page) -> None:
    page.evaluate("""() => {
        const rain = document.querySelector('[data-testid="matrix-rain"]');
        if (rain) rain.style.visibility = 'hidden';
    }""")


# AC-369
def test_every_switch_stands_out_when_on_in_every_theme(page: Page, app_url: str, hydrated) -> None:
    page.route("**/api/v1/folders/pick",
               lambda r: r.fulfill(json={"folder": {"path": "/Users/me/house"}, "files": []}))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("attach-btn").click()
    expect(page.get_by_test_id("folder-chip")).to_contain_text("house")
    on_page = page.evaluate("[...document.querySelectorAll('[aria-pressed]')].map(e => e.dataset.testid)")
    assert set(on_page) == set(SWITCHES), "a switch is not checked here"

    weak, themes, pressed = [], set(), set()
    for _ in range(THEMES):
        theme = _theme(page)
        themes.add(theme)
        _hide_rain(page)
        for name, lit in SWITCHES.items():
            switch = page.get_by_test_id(name)
            if name == "rain-toggle" and theme != "matrix":
                expect(switch).to_be_hidden()
                continue
            pressed.add(name)
            expect(switch).to_have_attribute("aria-pressed", "false")
            page.get_by_test_id("message-input").hover()
            off = _picture(page, lit)
            switch.click()
            expect(switch).to_have_attribute("aria-pressed", "true")
            page.get_by_test_id("message-input").hover()
            on = _picture(page, lit).resize(off.size)
            while switch.get_attribute("aria-pressed") == "true":  # 3D has several looks
                switch.click()
            apart, before, after = _apart(off, on), _strength(off), _strength(on)
            print(f"{theme} {name}: apart {apart:.1f}, off {before:.1f}, on {after:.1f}")
            if apart < CHANGED or after < STRONGER * before:
                weak.append(f"{theme} {name}: apart {apart:.1f}, off {before:.1f}, on {after:.1f}")
        _next_theme(page)
    assert len(themes) == THEMES and pressed == set(SWITCHES)
    assert not weak, "on does not stand out from off:\n" + "\n".join(weak)


# AC-370
def test_the_chosen_row_stands_out_in_every_theme(page: Page, app_url: str) -> None:
    page.goto(app_url)
    for text in ("first question here", "second question here"):
        page.get_by_test_id("new-thread-btn").click()
        expect(page.get_by_test_id("msg-user")).to_have_count(0)
        page.get_by_test_id("message-input").fill(text)
        page.get_by_test_id("send-btn").click()
        expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")

    def background(row) -> Image.Image:
        shot = Image.open(io.BytesIO(row.screenshot(animations="disabled"))).convert("RGB")
        return Image.new("RGB", (1, 1), _main_colour(shot))

    weak, themes = [], set()
    for _ in range(THEMES):
        theme = _theme(page)
        themes.add(theme)
        _hide_rain(page)
        page.get_by_test_id("message-input").hover()
        chats = page.get_by_test_id("thread-item")
        expect(chats.nth(0)).to_have_attribute("data-active", "true")
        pairs = {"open chat": _apart(background(chats.nth(0)), background(chats.nth(1)))}
        page.get_by_test_id("jump-btn").click()
        rows = page.get_by_test_id("jump-row")
        expect(rows.nth(0)).to_have_attribute("aria-selected", "true")
        pairs["quick jump row"] = _apart(background(rows.nth(0)), background(rows.nth(1)))
        page.keyboard.press("Escape")
        expect(page.get_by_test_id("jump-modal")).to_be_hidden()
        for name, apart in pairs.items():
            print(f"{theme} {name}: apart {apart:.1f}")
            if apart < ROW_CHANGED:
                weak.append(f"{theme} {name}: apart {apart:.1f}")
        _next_theme(page)
    assert len(themes) == THEMES
    assert not weak, "the chosen row does not stand out:\n" + "\n".join(weak)
