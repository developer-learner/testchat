"""Browser checks for XLSX attachments and pre-hydration model picker lock (M3, AC-259..AC-262)."""

from io import BytesIO

from openpyxl import Workbook
from playwright.sync_api import Page, expect

A = {
    "id": "chosen",
    "source": "router",
    "identity": "a" * 64,
    "display_name": "Qwen",
    "quant": "Q8",
    "engine": "splash",
    "runtime": "splash",
}
B = {**A, "id": "alternate", "display_name": "Other", "identity": "b" * 64}


def _xlsx_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Inventory"
    ws.append(["SKU", "Stock"])
    ws.append(["Saffron-408", 42])
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


SHEET_FILE = {
    "name": "inventory.xlsx",
    "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "buffer": _xlsx_bytes(),
}
LEGACY_XLS = {
    "name": "old.xls",
    "mimeType": "application/vnd.ms-excel",
    "buffer": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 32,
}


def _send(page: Page, text: str, n: int) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("Hello there")


def test_xlsx_picker_preview_send_and_followup(page: Page, app_url, hydrated, last_chat_request):
    """AC-259, AC-260, AC-261."""
    page.goto(app_url)
    hydrated()
    accept = page.get_by_test_id("attachment-input").get_attribute("accept") or ""
    exts = {part.strip() for part in accept.split(",")}
    assert ".xlsx" in exts and ".xls" not in exts

    box = page.get_by_test_id("message-input")
    box.fill("How much Saffron?")
    page.get_by_test_id("attachment-input").set_input_files(SHEET_FILE)
    chip = page.get_by_test_id("attachment-preview")
    expect(chip).to_have_count(1)
    expect(chip).to_contain_text("inventory.xlsx")
    expect(chip.get_by_test_id("attachment-thumb")).to_have_count(0)

    page.get_by_test_id("attachment-input").set_input_files(LEGACY_XLS)
    expect(page.get_by_test_id("attachment-error")).to_contain_text("Unsupported")
    expect(chip).to_have_count(1)
    expect(box).to_have_value("How much Saffron?")

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url
        and r.request.method == "PUT"
        and "inventory.xlsx" in (r.request.post_data or "")
        and "Hello there" in (r.request.post_data or "")
        and r.ok
    ):
        page.get_by_test_id("send-btn").click()
        expect(page.get_by_test_id("msg-assistant").first).to_contain_text("Hello there")

    first_req = str(last_chat_request()["messages"])
    assert "Sheet: Inventory" in first_req and "Saffron-408" in first_req

    page.reload()
    hydrated()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("inventory.xlsx")
    _send(page, "Check again", 2)
    second_msgs = last_chat_request()["messages"]
    assert str(second_msgs).count("Saffron-408") == 1


def test_model_picker_disabled_until_history_loads(page: Page, app_url, hydrated):
    """AC-262."""
    page.route(
        "**/api/v1/models",
        lambda route: route.fulfill(
            json={"models": [A, B], "router": {"configured": True, "reachable": True}}
        ),
    )
    page.add_init_script(
        """
        (function () {
          var nativeFetch = window.fetch.bind(window);
          var firstPage = !sessionStorage.getItem('__tcReloaded');
          sessionStorage.setItem('__tcReloaded', '1');
          var state = {gets: 0, releaseReload: null};
          state.retryGate = new Promise(function (r) { state.releaseRetry = r; });
          state.reloadGate = new Promise(function (r) { state.releaseReload = r; });
          window.__tcM3Gate = state;
          window.fetch = function (input, init) {
            var url = typeof input === 'string' ? input : input.url;
            var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
            var caller = (new Error()).stack || '';
            var isHydration = caller.indexOf('/static/app.js') !== -1;
            if (url.endsWith('/api/v1/threads') && method === 'GET' && isHydration) {
              state.gets += 1;
              if (firstPage && state.gets === 1) {
                return Promise.reject(new TypeError('transient history outage'));
              }
              if (firstPage && state.gets === 2) {
                return state.retryGate.then(function () { return nativeFetch(input, init); });
              }
              if (!firstPage && state.gets === 1) {
                return state.reloadGate.then(function () { return nativeFetch(input, init); });
              }
            }
            return nativeFetch(input, init);
          };
        })();
        """
    )

    page.goto(app_url)
    select = page.get_by_test_id("model-select")
    expect(select).to_contain_text("Qwen")
    expect(page.get_by_test_id("history-status")).to_have_text("history unavailable — retrying")
    expect(select).to_be_disabled()
    expect(page.get_by_test_id("send-btn")).to_be_disabled()

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT" and r.ok
    ):
        page.evaluate("window.__tcM3Gate.releaseRetry()")
        hydrated()
    expect(page.get_by_test_id("history-status")).to_have_text("")
    expect(select).to_be_enabled()
    select.select_option("alternate")
    expect(select).to_have_value("alternate")

    page.reload()
    expect(select).to_contain_text("Qwen")
    expect(select).to_be_disabled()
    page.evaluate("window.__tcM3Gate.releaseReload()")
    hydrated()
    expect(select).to_be_enabled()
    expect(select).to_have_value("alternate")
