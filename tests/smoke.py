"""Run against a local server on port 8080. Optional argument overrides the URL."""

import os
import sys
from playwright.sync_api import sync_playwright


def click(selector):
    page.locator(selector).first.click()


def text(selector):
    return page.locator(selector).first.inner_text()


def download(selector):
    with page.expect_download() as event:
        click(selector)
    assert event.value.path().stat().st_size > 0


with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    page = browser.new_page(viewport={"width": 1360, "height": 910})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080/")
    page.wait_for_function(
        'document.querySelectorAll("[data-label]").length===4 && document.querySelector("#progress").hidden',
        timeout=15000,
    )
    page.fill('[data-label="0"]', "Welcome")
    download("#json")
    click('[data-del="8"]')
    assert text("#count") == "3 frames"
    page.evaluate("document.querySelector('video').currentTime=6")
    page.wait_for_timeout(500)
    click("#mark")
    assert text("#count") == "4 frames"
    page.fill("#threshold", "60")
    page.fill("#threshold", "18")
    assert text("#count") == "4 frames"
    assert page.input_value('[data-label="0"]') == "Welcome"
    click("#restore")
    assert text("#count") == "5 frames"
    page.set_viewport_size({"width": 385, "height": 840})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors, errors
    browser.close()
    print("Browser checks passed")
