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
window.playStatus = sessionStorage.getItem('mockPlay') || 'absent';
window.Capacitor = {
  PluginHeaders:['App','ClinicPlay','AdMob','TextToSpeech'].map(name => ({name, methods:[
    {name:'addListener',rtype:'callback'},
    ...['restore','purchase','speak','stop','removeListener','showBanner','removeBanner',
        'initialize','minimizeApp'].map(name=>({name,rtype:'promise'}))
  ]})),
  nativeCallback(plugin,method,opts,cb) {
    (listeners[opts.eventName] ??= []).push(cb);
    return String(listeners[opts.eventName].length);
  },
  async nativePromise(plugin,method,opts) {
    calls.push(method);
    if (plugin==='ClinicPlay') {
      if (window.offlineBilling) throw Error('No connection');
      return {status:window.playStatus};
    }
    if (method==='speak') {
      window.spoken = opts.text;
      if (window.failTTS) throw Error('Voice missing');
    }
    return {};
  }
};
"""
AUDIO = """
localStorage.setItem('clinicbridge_pro_unlocked','true');
localStorage.setItem('cb_lang','zh');
window.Audio = class {
  constructor(path) { window.clip = path; window.player = this; }
  pause() {}
  play() { return window.useSpeech ? Promise.reject(Error('No MP3')) : Promise.resolve(); }
};
Object.defineProperty(window,'speechSynthesis',{value:{cancel(){},speak(s){window.spoken=s.text;}}});
"""


def run(browser, native):
    page = browser.new_page(viewport={"width": 360, "height": 780})
    page.set_default_timeout(10000)
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == 'error' else None)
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
    page.add_style_tag(content=':root{--top:30px;--bottom:27px;--left:4px;--right:4px}')
    assert js("parseFloat(getComputedStyle(document.querySelector('.top')).paddingTop) >= 30")
    assert js("parseFloat(getComputedStyle(document.querySelector('.app')).paddingBottom) >= 27")
    assert js("parseFloat(getComputedStyle(document.querySelector('#proModal')).paddingBottom) >= 27")
    page.context.set_offline(True)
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

    wait("calls.includes('purchase')")
    assert not js('ClinicBilling.isPro()')
    for state, message in [('pending','Payment pending'), ('cancelled','cancelled'),
                           ('timeout','timed out'), ('invalid','could not be verified'),
                           ('ackRetry','finish activation')]:
        js("s => window.playStatus=s", state)
        click('#unlockBtn')
        wait("s => document.querySelector('#billingStatus').textContent.includes(s)", arg=message)
        assert not js('ClinicBilling.isPro()')
    js("window.offlineBilling = true")
    click('#restoreBtn')
    wait("document.querySelector('#billingStatus').textContent.includes('unavailable')")
    js("window.offlineBilling = false; window.playStatus='absent'")
    click('#restoreBtn')
    wait("document.querySelector('#billingStatus').textContent.includes('No active')")
    js("emitNative('ownership',{status:'owned'})")
    wait("ClinicBilling.isPro() && calls.includes('removeBanner')")
    page.wait_for_selector('#proModal',state='hidden')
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
                else:
                    js("player.onended()")
                assert not js("document.querySelector('[aria-busy=true]')")
                card.locator('.star').click()
                assert card.locator('.star').get_attribute('aria-pressed') == 'true'
                card.locator('.show').click()
                assert page.locator('#showPhon').inner_text() == guide
                click('#showAudio')
                js("emitNative('backButton',{})")
                page.wait_for_selector('#showcase',state='hidden')
                card.locator('.star').click()
                assert page.locator('.phrase').count() == 5 and page.inner_text('#categoryTitle') == title
            click('#backBtn')
            page.wait_for_selector('#home')
    click('#settingsBtn')
    page.select_option('#voiceMode','speech')
    js("emitNative('backButton',{})")
    page.wait_for_selector('#settings', state='hidden')
    click('[data-cat=vitals]')
    js("window.failTTS=true;window.useSpeech=false")
    click('.play')
    wait('player.onended !== null')
    js("window.oldError=player.onerror")
    click('.star')
    assert page.locator('.phrase').count() == 5
    click('.play')
    js("oldError()")
    assert js("document.querySelectorAll('[aria-busy=true]').length") == 1
    click('#flipBtn')
    assert not js("document.querySelector('[aria-busy=true]')")
    js("window.failTTS=false")
    for code in data['languages']:
        click('[data-lang=' + code + ']')
        for key, sel in [('pain','#painQuestion'),('where','#whereQuestion')]:
            text = page.inner_text(sel)
            assert all(data['board'][c][key] in text for c in ['en',code])
        for i in range(11):
            btn = page.locator(f'[data-pain="{i}"]')
            btn.evaluate('(el) => el.click()')
            assert all(data['pain'][c][i] in page.inner_text('#painLabel') for c in [code,'en'])
        for name, labels in data['body'].items():
            btn = page.locator(f'[data-body="{name}"]')
            btn.evaluate('(el) => el.dispatchEvent(new MouseEvent("click"))')
            assert all(labels[c] in page.inner_text('#bodyLabel') for c in [code,'en'])
        for response in data['responses']:
            btn = page.locator('[data-response=' + response['id'] + ']')
            assert response['t'][code] in btn.inner_text() and response['en'] in btn.inner_text()
            btn.evaluate('(el) => el.click()')
        assert js('document.documentElement.scrollWidth <= innerWidth')
    js("emitNative('backButton',{})")
    page.wait_for_selector('#phraseView')
    assert page.locator('.phrase').count()==5
    js("emitNative('backButton',{})")
    page.wait_for_selector('#home')
    assert not js("calls.includes('minimizeApp')")
    js("emitNative('resume',{})")
    wait("!ClinicBilling.isPro()")
    assert page.locator('.lang.active').get_attribute('data-lang') == 'es'
    click('[data-lang=fr]')
    js("emitNative('backButton',{})")
    page.wait_for_selector('#proModal',state='hidden')
    click('[data-lang=fr]')
    js("window.playStatus='owned'")
    click('#restoreBtn')
    wait("ClinicBilling.isPro()")
    assert page.locator('.lang.active').get_attribute('data-lang') == 'fr'
    page.wait_for_selector('#proModal',state='hidden')
    click('#settingsBtn')
    click('#settingsRestore')
    page.go_back()
    page.wait_for_selector('#settings',state='hidden')
    page.set_viewport_size({'width': 780, 'height': 360})
    click('#flipBtn')
    assert js('document.documentElement.scrollWidth <= innerWidth')
    click('#flipBtn')
    page.wait_for_selector('#home')
    page.context.set_offline(False)
    js("sessionStorage.setItem('mockPlay','owned')")
    page.reload()
    wait("ClinicBilling.isPro()")
    assert page.locator('[data-fav]').count() == 1
    assert not errors, errors
    page.close()


if __name__ == '__main__':
    with sync_playwright() as driver:
        chrome = driver.chromium.launch(executable_path=os.getenv('CHROME_BIN') or shutil.which('google-chrome') or shutil.which('chromium'))
        run(chrome, False)
        run(chrome, True)
        chrome.close()
        print('PASS — billing, favorites, pronunciation, bilingual board and Back')
