from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    page = b.new_page()
    page.on("pageerror", lambda e: print(e))
    page.goto("http://127.0.0.1:8000")
    if page.locator("#sample").is_visible():
        page.click("#sample")
    else:
        page.select_option("#films", label="Half-court drill.mp4")
    page.wait_for_selector("#hits button")
    page.fill("#q", "Morgan layup")
    page.press("#q", "Enter")
    page.wait_for_selector('#hits button:has-text("CLIP")', timeout=8000)
    page.locator("#hits button").first.click()
    page.wait_for_timeout(800)
    assert page.evaluate(
        "()=>video.currentTime>=24 && video.currentTime<26 && !video.paused"
    )
    page.select_option("#period", "1")
    page.wait_for_selector("#hits button:has-text('P1')")
    assert not page.locator('#hits button:has-text("P2")').count()
    before = page.locator("#films option").count()
    page.click("#add")
    page.set_input_files("[name=video]", "drill.mp4")
    page.set_input_files("#csv", "drill.csv")
    page.click("#upload .lime")
    page.wait_for_function(
        "n=>document.querySelector('#films').options.length>n", arg=before
    )
    print("Sample, search, playback, period filter and MP4/CSV upload passed")
