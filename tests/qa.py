"""Run after npm run build:billing with Python Playwright and Chrome/Chromium."""
import json
import os
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

WWW = Path(__file__).resolve().parents[1] / "www"
# Exercise the real bundle, with only native calls and audio output stubbed.
NATIVE = """
window.androidBridge = {};
window.calls = [];
window.listeners = {};
window.emitNative = (event, data) => listeners[event].forEach(cb => cb(data));
window.inventory = [];
window.item = {
  packageName:'com.evergreendigital.clinicbridge', productIds:['clinicbridge_pro_unlock'],
  purchaseToken:'test-token', signature:'test-signature', getPurchaseState:1, acknowledged:false
};
window.Capacitor = {
  PluginHeaders:['App','PurchasePlugin','AdMob'].map(name => ({name, methods:[
    {name:'addListener',rtype:'callback'},
    ...['init','removeListener','getAvailableProducts','getPurchases','buy','acknowledgePurchase',
        'showBanner','removeBanner','initialize','minimizeApp'].map(name=>({name,rtype:'promise'}))
  ]})),
  nativeCallback(plugin,method,opts,cb) {
    (listeners[opts.eventName] ??= []).push(cb);
    return String(listeners[opts.eventName].length);
  },
  async nativePromise(plugin,method,opts) {
    calls.push(method);
    if (method==='getAvailableProducts') return {products:[{
      productId:'clinicbridge_pro_unlock',product_type:'inapp',product_format:'v11.0',
      title:'ClinicBridge Pro',description:'Pro',formatted_price:'$4.99',
      price_amount_micros:4990000,price_currency_code:'USD'
    }]};
    if (method==='getPurchases') setTimeout(()=>emitNative('setPurchases',{purchases:inventory}),10);
    if (method==='buy' && opts.productId!=='clinicbridge_pro_unlock') throw Error('Wrong SKU');
    return {};
  }
};
"""
AUDIO = """
localStorage.setItem('clinicbridge_pro_unlocked','true');
localStorage.setItem('cb_lang','zh');
window.Audio = class {
  constructor(path) { window.clip = path; }
  pause() {}
  play() { return window.useSpeech ? Promise.reject(Error('No MP3')) : Promise.resolve(); }
};
Object.defineProperty(window,'speechSynthesis',{value:{cancel(){},speak(s){window.spoken=s.text;}}});
"""


def run(browser, native):
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.add_init_script(AUDIO + (NATIVE if native else ""))
    page.route("https://clinic.test/**", lambda route: route.fulfill(
        path=WWW / route.request.url.split("/")[-1]))
    page.goto("https://clinic.test/index.html")
    click, js, wait = page.click, page.evaluate, page.wait_for_function
    data = json.loads(page.locator('#phrase-data').text_content())
    assert len(data['phrases']) == 20 and len(data['languages']) == 10
    for phrase in data['phrases']:
        guide = phrase['guide']
        assert any(c in guide['pinyin'].lower() for c in 'āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ')
        assert guide['zh'].strip() and any(c.isupper() for c in guide['es'])
    assert page.locator('.lang.active').get_attribute('data-lang') == 'es'
    assert not js("ClinicBilling.isPro() || ClinicBilling.setPro")
    click('[data-lang=zh]')
    assert page.locator('#proModal button').count() == 3
    assert not page.locator('#proModal input').count()
    click('#unlockBtn')
    if not native:
        click('#restoreBtn')
        assert not js('ClinicBilling.isPro()')
        click('#closeModal')
        click('#flipBtn')
        page.go_back()
        page.wait_for_selector('#home')
        assert not errors, errors
        page.close()
        return

    wait("calls.includes('buy')")
    assert not js('ClinicBilling.isPro()')
    invalid = [{'getPurchaseState': 2}, {'productIds': ['other']}, {'consumed': True},
               {'packageName': 'other'}, {'purchaseToken': ''}, {'signature': ''}]
    for idx, fields in enumerate(invalid):
        js("props => emitNative('setPurchases',{purchases:[{...item,...props}]})",
           {'purchaseToken': f'invalid-{idx}', **fields})
        assert not js('ClinicBilling.isPro()')
    click('#restoreBtn')
    wait("document.querySelector('#billingStatus').textContent.includes('No active')")
    js("emitNative('purchasesUpdated',{purchases:[item]})")
    wait("ClinicBilling.isPro() && calls.includes('removeBanner') && calls.includes('acknowledgePurchase')")
    assert page.locator('.lang.active').get_attribute('data-lang') == 'zh'
    for code in ['zh', 'es']:
        click('[data-lang=' + code + ']')
        for cat in ['vitals','blood','urine','ekg']:
            click('[data-cat=' + cat + ']')
            title = page.inner_text('#categoryTitle')
            for p in [x for x in data['phrases'] if x['cat'] == cat]:
                card = page.locator('article[data-id=' + p['id'] + ']')
                guide = card.locator('.phon').inner_text()
                assert p['guide'][code] in guide
                if code == 'zh':
                    assert p['guide']['pinyin'] in guide
                js("window.useSpeech = " + str(code == 'es').lower())
                card.locator('.play').click()
                assert js("clip") == f"./audio/{code}/{p['id']}.mp3"
                if code == 'es':
                    assert js('spoken') == p['t'][code]
                card.locator('.star').click()
                assert card.locator('.star').get_attribute('aria-pressed') == 'true'
                card.locator('.show').click()
                assert page.locator('#showPhon').inner_text() == guide
                click('#showAudio')
                js("emitNative('backButton',{})")
                card.locator('.star').click()
                assert page.locator('.phrase').count() == 5 and page.inner_text('#categoryTitle') == title
            click('#backBtn')
            page.wait_for_selector('#home')
    click('[data-cat=vitals]')
    click('#flipBtn')
    for code in data['languages']:
        click('[data-lang=' + code + ']')
        for key, sel in [('pain','#painQuestion'),('where','#whereQuestion')]:
            text = page.inner_text(sel)
            assert all(data['board'][c][key] in text for c in ['en',code])
        click('[data-pain="3"]')
        assert data['pain'][code][3] in page.inner_text('#painLabel')
        click('[data-body=head]')
        assert data['body']['head'][code] == page.inner_text('#bodyLabel')
        assert page.locator('.response').count() == 4
    js("emitNative('backButton',{})")
    page.wait_for_selector('#home')
    assert not js("calls.includes('minimizeApp')")
    js("emitNative('resume',{})")
    wait("!ClinicBilling.isPro()")
    assert page.locator('.lang.active').get_attribute('data-lang') == 'es'
    click('[data-lang=fr]')
    js("window.inventory = [{...item, acknowledged:true}]")
    click('#restoreBtn')
    wait("ClinicBilling.isPro()")
    assert page.locator('.lang.active').get_attribute('data-lang') == 'fr'
    assert not errors, errors
    page.close()


if __name__ == '__main__':
    with sync_playwright() as driver:
        chrome = driver.chromium.launch(executable_path=os.getenv('CHROME_BIN') or shutil.which('google-chrome') or shutil.which('chromium'))
        run(chrome, False)
        run(chrome, True)
        chrome.close()
        print('PASS — billing, favorites, pronunciation, bilingual board and Back')
