"""Browser regression against read-only instance only."""

from playwright.sync_api import sync_playwright
from urllib.request import urlopen

url = "http://127.0.0.1:8001"
assert urlopen(url + "/api/offline").read() == b"true"
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url + "/experiment", wait_until="networkidle")

    def read(selector):
        return page.locator("#" + selector).inner_text()

    print(errors, read("fault"), read("count"), read("max"), read("clip"))
    assert page.is_disabled("#start") and page.is_disabled("#connect")
    assert read("count") == "8,000" and read("clip") == "0"
    assert page.is_visible("#attach") and page.is_disabled("#attach")
    assert page.is_visible("#board")
    page.select_option("#saved", "high")
    page.wait_for_function(
        "document.querySelector('#clip').textContent==='2788'", timeout=4000
    )
    page.select_option("#scale", "steps")
    with page.expect_download() as download:
        page.click("#csv")
    assert len(download.value.path().read_text().splitlines()) == 8001
    page.select_option("#tech", "TL")
    assert page.is_visible("#kinetic")
    page.set_viewport_size({"width": 390, "height": 850})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(url + "/experiment?view=d2", wait_until="networkidle")
    print(page.title().encode(), errors)
    assert not errors
    page.set_viewport_size({"width": 1366, "height": 768})
    page.route("**/api/offline", lambda r: r.fulfill(json=False))
    page.route(
        "**/api/studio/info",
        lambda r: r.fulfill(
            json={
                **r.fetch().json(),
                "ports": ["COM12", "COM77"],
                "serial": {"port": "COM12", "baud": 9600, "connected": True},
            }
        ),
    )

    state = {"armed": False, "position": None, "light": 0}

    def board(route):
        req = route.request.post_data_json
        assert req["port"] == "COM77"
        if req["op"] == "arm":
            state["armed"] = True
        if req["op"] == "off":
            state["armed"] = False
        if req["op"] == "set":
            assert state["armed"]
            if req["key"] == "home":
                state["position"] = 200
            if req["key"] == "excitation_nm":
                state["position"] = req["value"]
            if req["key"] == "light_pct":
                state["light"] = req["value"]
        route.fulfill(
            json={
                "device": "LAB_AVR",
                "connected": req["op"] != "close",
                "armed": state["armed"],
                "model": 2450,
                "motion": 0,
                "excitation_nm": state["position"],
                "rtd_C": -190.0,
                "thermocouple_C": 780.0,
                "light_pct": state["light"],
                "temperature_C": 25,
                "field_V_cm": 0,
                "limits": {
                    "light_pct": [0, 100],
                    "home": [0, 1],
                    "excitation_nm": [200, 800],
                },
            }
        )

    page.route("**/api/studio/accessory?*", board)
    page.goto(url + "/experiment", wait_until="networkidle")
    assert page.locator("#board").input_value() == "COM77"
    assert page.locator("#board option").count() == 1
    assert page.locator("#attach").bounding_box()["y"] < 200
    page.click("#attach", timeout=3000)
    page.wait_for_selector("#close", timeout=3000)
    assert page.is_visible("#arm") and page.is_disabled("#set")
    page.set_default_timeout(4000)
    assert "780" in page.inner_text("#readouts")
    page.click("#arm")
    assert not state["armed"]
    page.click("#approve")
    page.wait_for_function("!document.querySelector('#set').disabled")
    page.fill("#value", "25")
    page.click("#set")
    page.click("#approve")
    page.wait_for_function(
        "document.querySelector('#readouts').innerText.includes('25 %')"
    )
    page.select_option("#key", "excitation_nm")
    assert page.is_disabled("#set")
    page.click("#home")
    page.click("#approve")
    page.wait_for_function("!document.querySelector('#set').disabled")
    page.fill("#value", "405")
    page.click("#set")
    page.click("#approve")
    page.wait_for_function(
        "document.querySelector('#readouts').innerText.includes('405 nm')"
    )
    page.click("#off")
    page.wait_for_function("document.querySelector('#set').disabled")
    assert not state["armed"]
    page.click("#close")
    page.wait_for_selector("#attach", timeout=3000)
    assert not errors, errors
    print("Arduino panel PASS")
    browser.close()
