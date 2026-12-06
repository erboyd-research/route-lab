"""Optional live browser test. Needs internet, Playwright and Chromium.
Run: uv run --with playwright python browser_check.py
Public example stops only; deterministic backend tests run via unittest.
"""
import json
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright, expect
from app import Handler

server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
thread = threading.Thread(target=server.serve_forever, daemon=True)
thread.start()
try:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 1100}, device_scale_factor=1)
        page.set_default_timeout(60000)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{server.server_port}')
        expect(page.locator('#live')).to_have_text('Road route ready')
        expect(page.locator('#stops > li')).to_have_count(4)
        assert page.evaluate('routeLab.result.geometry.coordinates.length > 10')
        assert page.evaluate('routeLab.result.duration_seconds <= routeLab.result.baseline_duration_seconds')
        assert page.evaluate('routeLab.result.route.join(",")') == '0,3,1,2,0'
        # Check that this really is a loaded map, not a blank tile placeholder.
        page.wait_for_function('document.querySelectorAll(".leaflet-tile-loaded").length > 3')
        page.wait_for_timeout(1000)
        page.screenshot(path=str(Path(__file__).with_name('preview.png')), full_page=True)
        initial_time = page.locator('#working-time').inner_text()
        page.locator('#service-time').fill('5')
        assert page.locator('#working-time').inner_text() != initial_time
        page.locator('#show-baseline').uncheck()
        assert page.evaluate('routeLab.result !== null')
        nav = page.locator('.navigation').first
        assert nav.get_attribute('href').startswith('https://www.google.com/maps/dir/?api=1')
        assert nav.get_attribute('rel') == 'noopener noreferrer'
        with page.expect_download() as download_info:
            page.locator('#export').click()
        download = download_info.value
        csv = Path(download.path()).read_text(encoding='utf-8-sig')
        assert 'Leg driving minutes' in csv and 'Lesnes Abbey' in csv
        marker = page.locator('.leaflet-marker-icon').nth(1)
        box = marker.bounding_box()
        x, y = box['x']+box['width']/2, box['y']+box['height']/2
        page.mouse.move(x, y);page.mouse.down();page.mouse.move(x-35, y+25, steps=8);page.mouse.up()
        expect(page.locator('#results')).to_be_hidden()
        expect(page.locator('#live')).to_have_text('Needs optimization')
        page.get_by_role('button', name='Load local example', exact=True).click()
        page.get_by_role('button', name='Make Belvedere station the depot', exact=True).click()
        expect(page.locator('#stops > li').first).to_contain_text('Belvedere station')
        page.get_by_role('button', name='Load local example', exact=True).click()
        page.locator('#postcode').fill('SE2 9RH')
        page.locator('#stop-name').fill('Public postcode example')
        page.locator('#lookup').click()
        expect(page.locator('#stops > li')).to_have_count(5)
        page.get_by_role('button', name='Remove Public postcode example', exact=True).click()
        page.locator('#postcode').fill('bad')
        page.locator('#lookup').click()
        expect(page.locator('#form-status')).to_contain_text('full UK postcode')
        page.locator('#return-depot').uncheck()
        page.locator('#optimize').click()
        expect(page.locator('#live')).to_have_text('Road route ready')
        assert page.evaluate('routeLab.result.route.length') == 4
        assert page.evaluate('routeLab.result.route.at(-1) !== 0')
        # Restore and capture the real default round on mobile too.
        page.locator('#return-depot').check()
        page.get_by_role('button', name='Load local example', exact=True).click()
        page.locator('#service-time').fill('2')
        page.locator('#optimize').click()
        expect(page.locator('#live')).to_have_text('Road route ready')
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(750)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile overflow'
        page.screenshot(path=str(Path(__file__).with_name('preview-mobile.png')), full_page=True)
        # Errors must be explicit, with no synthetic road fallback.
        page.route('**/api/plan', lambda route: route.fulfill(status=503,content_type='application/json',body=json.dumps({'error':'Test service unavailable'})))
        page.locator('#optimize').click()
        expect(page.locator('#live')).to_have_text('Route unavailable')
        expect(page.locator('#status')).to_contain_text('No straight-line fallback')
        expect(page.locator('#results')).to_be_hidden()
        page.unroute('**/api/plan')
        # A response for old stops must not repopulate stale results.
        def edit_while_requesting(route):
            page.get_by_role('button', name='Clear deliveries', exact=True).click()
            route.fulfill(status=200,content_type='application/json',body='{}')
        page.route('**/api/plan', edit_while_requesting)
        page.locator('#optimize').click()
        expect(page.locator('#stops > li')).to_have_count(1)
        expect(page.locator('#results')).to_be_hidden()
        expect(page.locator('#optimize')).to_be_disabled()
        page.unroute('**/api/plan')
        # Check exact-coordinate entry, names as text (not HTML), and capacity.
        page.locator('summary').click()
        page.locator('#stop-name').fill('<img src=x onerror=alert(1)>')
        page.locator('#latitude').fill('51.495')
        page.locator('#longitude').fill('0.125')
        page.locator('#add-coordinates').click()
        expect(page.locator('#stops > li')).to_have_count(2)
        expect(page.locator('#stops img')).to_have_count(0)
        for i in range(10):
            page.evaluate('routeLab.map.fire("click", {latlng: L.latLng(51.49, 0.12)})')
        expect(page.locator('#stops > li')).to_have_count(12)
        expect(page.locator('#lookup')).to_be_disabled()
        page.evaluate('routeLab.map.fire("click", {latlng: L.latLng(51.49, 0.12)})')
        expect(page.locator('#stops > li')).to_have_count(12)
        # Existing offline sandbox remains operational.
        page.goto(f'http://127.0.0.1:{server.server_port}/sandbox.html')
        expect(page.locator('#saving')).to_have_text('51.1%')
        assert not errors, errors
        browser.close()
        print('Live browser checks passed: real map tiles, road geometry, postcode, drag, depot, open route, CSV, navigation, service times, outages, stale responses, limits, mobile layout and original sandbox.')
finally:
    server.shutdown()
    server.server_close()
    thread.join()
