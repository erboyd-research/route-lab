"""Optional browser smoke test: uv run --with playwright python browser_check.py"""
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
        page = browser.new_page(viewport={'width': 1440, 'height': 1060}, device_scale_factor=1)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{server.server_port}')
        expect(page.locator('#saving')).to_have_text('51.1%')
        expect(page.locator('#markers > g')).to_have_count(9)
        page.screenshot(path=str(Path(__file__).with_name('preview.png')), full_page=True)
        page.get_by_role('button', name='Add stop', exact=True).click()
        expect(page.locator('#markers > g')).to_have_count(10)
        expect(page.locator('#live')).to_have_text('Exact solution')
        page.get_by_role('button', name='Remove last').click()
        expect(page.locator('#saving')).to_have_text('51.1%')
        page.locator('#show-baseline').uncheck()
        expect(page.locator('#baseline')).to_be_hidden()
        marker = page.locator('[data-index="1"]')
        box = marker.bounding_box()
        x, y = box['x'] + box['width']/2, box['y'] + box['height']/2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x-100, y+80, steps=8)
        page.mouse.up()
        expect(page.locator('#live')).to_have_text('Exact solution')
        assert page.locator('#saving').inner_text() != '51.1%'
        page.get_by_role('button', name='Reset', exact=True).click()
        expect(page.locator('#saving')).to_have_text('51.1%')
        # An empty-map click adds a stop; capacity and empty routes remain usable.
        page.locator('#map').click(position={'x': 300, 'y': 250})
        expect(page.locator('#markers > g')).to_have_count(10)
        for _ in range(2):
            page.get_by_role('button', name='Add stop', exact=True).click()
        expect(page.locator('#add')).to_be_disabled()
        for _ in range(11):
            page.get_by_role('button', name='Remove last').click()
        expect(page.locator('#saving')).to_have_text('0.0%')
        expect(page.locator('#undo')).to_be_disabled()
        page.get_by_role('button', name='Reset', exact=True).click()
        expect(page.locator('#saving')).to_have_text('51.1%')
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile overflow'
        page.screenshot(path=str(Path(__file__).with_name('preview-mobile.png')), full_page=True)
        assert not errors, errors
        browser.close()
        print('Browser checks passed: initial solve, add, remove, drag, toggle, reset, limits, mobile layout; no JavaScript errors.')
finally:
    server.shutdown()
    server.server_close()
    thread.join()
