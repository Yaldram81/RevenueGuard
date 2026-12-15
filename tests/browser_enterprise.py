"""Browser UI smoke test with real FastAPI TestClient request bridge (no network listener)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os,shutil,json
from playwright.sync_api import sync_playwright
from fastapi.testclient import TestClient
import serve
ROOT=Path(__file__).resolve().parents[1]
with TemporaryDirectory() as td:
    tmp=Path(td);shutil.copy2(ROOT/'outputs/assurance.sqlite',tmp/'assurance.sqlite');serve.DB=tmp/'assurance.sqlite';client=TestClient(serve.app)
    def request(url,options):
        r=client.request(options.get('method','GET'),url,headers=options.get('headers',{}),content=options.get('body'));return {'ok':r.is_success,'status':r.status_code,'text':r.text,'type':r.headers.get('content-type','text/plain')}
    shim="""<script>window.fetch=async (url,opts={})=>{const r=await window.rgFetch(url,opts);return {ok:r.ok,status:r.status,headers:{get:()=>r.type},text:async()=>r.text,json:async()=>JSON.parse(r.text)}};</script>"""
    with sync_playwright() as w:
        b=w.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.expose_function('rgFetch',request);html=client.get('/enterprise').text;page.set_content(html.replace('<script>',shim+'<script>',1));page.wait_for_selector('#metrics table');page.wait_for_selector('#replay table');assert '40.7%' in page.locator('#metrics').inner_text();assert '100000' in page.locator('#replay').inner_text();page.locator('#proposal button').click();page.wait_for_function("document.querySelector('#result').textContent.includes('Pending')");page.locator('#decision button').click();page.wait_for_function("document.querySelector('#result').textContent.includes('Approved')");page.locator('#report button').click();page.wait_for_function("document.querySelector('#brief').textContent.includes('350.00')");page.screenshot(path=str(ROOT/'docs/enterprise.png'),full_page=True);assert not errors,errors
        page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+2');page.screenshot(path=str(ROOT/'docs/enterprise_mobile.png'),full_page=True);b.close();print('Enterprise browser UI + FastAPI request bridge: model lab, replay, proposal, checker decision, evidence brief, responsive layout: PASS')
