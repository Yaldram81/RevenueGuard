"""Optional browser smoke test; needs playwright + Chromium. Run from repository root."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
ROOT=Path(__file__).resolve().parents[1]
with sync_playwright() as w:
    b=w.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox']); page=b.new_page(viewport={'width':1440,'height':960},device_scale_factor=1); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content((ROOT/'static/dashboard.html').read_text(),wait_until='load')
    assert '100,000 rated events' in page.locator('#kpis').inner_text();page.screenshot(path=str(ROOT/'docs/overview.png'),full_page=True)
    page.select_option('#region','Islamabad');assert '100,000 rated events' not in page.locator('#kpis').inner_text();page.click('#reset');assert '100,000 rated events' in page.locator('#kpis').inner_text()
    page.click('button[data-tab=fraud]');assert '969' in page.locator('#fraudKpis').inner_text();page.screenshot(path=str(ROOT/'docs/fraud.png'),full_page=True)
    page.click('button[data-tab=cases]');page.locator('.case-link').first.click();assert 'Investigation history' in page.locator('#caseDetail').inner_text();page.screenshot(path=str(ROOT/'docs/investigation.png'),full_page=True)
    page.click('button[data-tab=controls]');assert 'RA08' in page.locator('#verification').inner_text();page.click('button[data-tab=about]');assert 'Analyst exports' in page.locator('#about').inner_text()
    assert not errors,errors
    page.set_viewport_size({'width':390,'height':844});page.click('button[data-tab=overview]');page.screenshot(path=str(ROOT/'docs/mobile.png'),full_page=True);assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+2')
    print('Browser QA: overview, filter/reset, fraud metrics, cases/detail, control registry, exports, mobile responsive layout: PASS');b.close()
