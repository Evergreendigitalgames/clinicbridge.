import { Capacitor, registerPlugin } from '@capacitor/core';
import { App } from '@capacitor/app';
import { TextToSpeech } from '@capacitor-community/text-to-speech';
import { AdMob, BannerAdSize, BannerAdPosition } from '@capacitor-community/admob';

const Play = registerPlugin('ClinicPlay');
const TEST_BANNER_ID = 'ca-app-pub-3940256099942544/6300978111';
const isNative = () => Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android';
let initialized, active, onChange, onStatus;
let owned = false, adsReady, showingBanner = false;
const isPro = () => owned;

async function syncBanner() {
  if (!isNative()) return;
  document.body.classList.toggle('ad-supported', !isPro());
  if (isPro()) {
    await AdMob.removeBanner().catch(() => {});
    return;
  }
  if (showingBanner) return;
  showingBanner = true;
  try {
    adsReady ??= AdMob.initialize({ initializeForTesting: true });
    await adsReady;
    if (isPro()) return;
    await AdMob.showBanner({
      adId: TEST_BANNER_ID, adSize: BannerAdSize.BANNER,
      position: BannerAdPosition.BOTTOM_CENTER, margin: 0, isTesting: true
    });
    if (isPro()) await AdMob.removeBanner();
  } catch {
    console.warn('ClinicBridge test banner unavailable');
  } finally {
    showingBanner = false;
  }
}


function apply(result) {
  const previous = owned;
  if (result.status === 'owned') owned = true;
  // A network error is not a revocation. Never grant access from local storage.
  if (['absent','invalid','pending'].includes(result.status)) owned = false;
  if (previous !== owned) {
    void syncBanner();
    onChange?.();
  }
  onStatus?.(result.status);
  return result.status;
}

function request(action) {
  if (!isNative()) return Promise.resolve(apply({status:'android'}));
  if (active) return active;
  let timer;
  const timeout = new Promise(resolve => {
    timer = setTimeout(() => resolve({status:'timeout'}), action === 'purchase' ? 205000 : 24000);
  });
  active = Promise.race([Play[action](), timeout])
    .catch(() => ({status:'unavailable'}))
    .then(apply)
    .finally(() => { clearTimeout(timer); active = null; });
  return active;
}

function initialize() {
  if (!isNative()) return;
  if (!initialized) {
    initialized = (async () => {
      await Play.addListener('ownership', apply);
      await App.addListener('resume', () => { if (!active) void request('restore'); });
      await request('restore');
      if (!owned) void syncBanner();
    })();
  }
  return initialized;
}

function onBack(handler) {
  if (!isNative()) return;
  App.addListener('backButton', () => {
    if (!handler()) App.minimizeApp().catch(() => {});
  }).catch(() => console.warn('Native back handler unavailable'));
}

window.ClinicBilling = Object.freeze({
  isNative, initialize, isPro, onBack,
  purchase: () => request('purchase'),
  restore: () => request('restore'),
  onChange(listener) { onChange = listener; },
  onStatus(listener) { onStatus = listener; },
  speak: (text, lang) => TextToSpeech.speak({ text, lang, rate: 0.94, queueStrategy: 0 }),
  stop: () => TextToSpeech.stop().catch(() => {})
});
