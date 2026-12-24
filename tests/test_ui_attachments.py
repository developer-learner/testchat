"""Use the running app and inspect the request received by its model stub."""
from playwright.sync_api import Page, expect

FILE = {"name": "orchard.txt", "mimeType": "text/plain", "buffer": b"Kestrel-593"}


def _attach(page):
    page.get_by_test_id("attachment-input").set_input_files(FILE)
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("orchard.txt")


def _send(page, text, n=1):
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("Hello there")


def test_collect_in_order(page: Page, app_url):
    """AC-234."""
    page.goto(app_url)
    result = page.evaluate("""async () => {
        const api = await import('/static/attachments.js');
        const item = {name:'old.md',size:1,data:'QQ==',text:'A'};
        return api.documentsFor([{role:'user',attachments:[item]},
            {role:'assistant',content:'hi'}, {role:'user',content:'no docs'}],
            [{...item, name:'new.md', text:'B'}]);
    }""")
    assert result == [{"name": "old.md", "text": "A"}, {"name": "new.md", "text": "B"}]


def test_preview_and_remove(page: Page, app_url, last_chat_request):
    """AC-235."""
    page.goto(app_url)
    expect(page.get_by_test_id("attach-btn")).to_be_visible()
    _attach(page)
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("11 B")
    page.get_by_test_id("attachment-remove").click()
    expect(page.get_by_test_id("attachment-preview")).to_have_count(0)
    _send(page, "plain")
    assert "Kestrel-593" not in str(last_chat_request())


def test_drop_and_invalid_file(page: Page, app_url):
    """AC-236."""
    page.goto(app_url)
    box = page.get_by_test_id("message-input")
    box.fill("keep my draft")
    box.evaluate("""el => {
        const dt = new DataTransfer();
        dt.items.add(new File(['peach'], 'fresh.csv', {type:'text/csv'}));
        el.dispatchEvent(new DragEvent('drop', {bubbles:true, cancelable:true, dataTransfer:dt}));
    }""")
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("fresh.csv")
    page.get_by_test_id("attachment-input").set_input_files(dict(FILE, name="bad.exe"))
    expect(page.get_by_test_id("attachment-error")).to_contain_text("Unsupported")
    expect(box).to_have_value("keep my draft")
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)


def test_restore_after_reload(page: Page, app_url, last_chat_request):
    """AC-237."""
    page.goto(app_url)
    _attach(page)
    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and "orchard.txt" in (r.request.post_data or "") and "Hello there" in (r.request.post_data or "") and r.ok
    ):
        _send(page, "read now")
    assert "Kestrel-593" in str(last_chat_request())
    expect(page.get_by_test_id("attachment-preview")).to_have_count(0)
    expect(page.get_by_test_id("save-status")).to_have_text("")
    page.reload()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("orchard.txt")
    expect(page.get_by_test_id("msg-assistant").first).to_contain_text("Hello there")
    _send(page, "and later?", 2)
    messages = last_chat_request()["messages"]
    assert str(messages).count("Kestrel-593") == 1
    assert "and later?" in messages[-1]["content"]
    assert "S2VzdHJlbC01OTM=" not in str(messages)


def test_isolate_conversations(page: Page, app_url, last_chat_request):
    """AC-238."""
    page.goto(app_url)
    _attach(page)
    _send(page, "first orchard")
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("orchard.txt")
    _attach(page)
    page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("attachment-preview")).to_have_count(0)
    expect(page.get_by_test_id("attachment-saved")).to_have_count(0)
    _send(page, "independent")
    assert "Kestrel-593" not in str(last_chat_request())
    page.get_by_test_id("thread-item").filter(has_text="first orchard").click()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("orchard.txt")
    _send(page, "follow up", 2)
    assert "Kestrel-593" in str(last_chat_request())


def test_display_saved_record(page: Page, app_url):
    """AC-240."""
    item = {"name": "prior.csv", "size": 3, "text": "a,b", "data": "YSxi"}
    message = {"role": "user", "content": "Saved question", "attachments": [item]}
    thread = {"id": 42, "title": "Prior", "messages": [message], "model": "alpha-model", "locked": True}
    result = page.request.put(app_url + "/api/v1/threads/42", data={"revision": 0, "thread": thread})
    assert result.ok
    page.goto(app_url)
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("prior.csv")
    expect(page.get_by_test_id("msg-user")).to_contain_text("Saved question")


def test_file_picked_before_an_empty_history_loads_is_kept(page: Page, app_url):
    """AC-303: the history answer is held back until the file is attached."""
    held = []
    page.route("**/api/v1/threads", lambda route: held.append(route)
               if route.request.method == "GET" else route.continue_())
    page.goto(app_url)
    _attach(page)
    expect(page.get_by_test_id("thread-item")).to_have_count(0)
    for route in held:
        route.continue_()
    expect(page.get_by_test_id("thread-item")).to_have_count(1)
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("orchard.txt")
    _send(page, "read it")
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("orchard.txt")
