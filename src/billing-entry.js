import { Capacitor } from '@capacitor/core';
import { App } from '@capacitor/app';
import { Platform, ProductType, PurchasePlugin, store } from 'capacitor-plugin-cdv-purchase';
import { AdMob, BannerAdSize, BannerAdPosition } from '@capacitor-community/admob';

const PRODUCT_ID = 'clinicbridge_pro_unlock';
const TEST_BANNER_ID = 'ca-app-pub-3940256099942544/6300978111';
const PLAY = Platform.GOOGLE_PLAY;
const PURCHASED = 1; // BillingClient Purchase.PurchaseState.PURCHASED
const isNative = () => Capacitor.isNativePlatform() && Capacitor.getPlatform() === 'android';
let startup, pendingRestore, activeToken, onChange;
let adsReady, showingBanner = false;
const isPro = () => !!activeToken;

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

// Only native Play snapshots can establish or clear ownership. A checkout
// promise, a local flag and the plugin's default validator are not proof.
function applyPurchases(purchases, fullSnapshot) {
  const matches = purchases.filter(p => p.productIds?.includes(PRODUCT_ID));
  if (!fullSnapshot && !matches.length) return;
  const purchase = matches.find(p =>
    p.getPurchaseState === PURCHASED && !p.consumed &&
    p.packageName === 'com.evergreendigital.clinicbridge' &&
    typeof p.purchaseToken === 'string' && p.purchaseToken && p.signature
  );
  const wasPro = isPro();
  activeToken = purchase?.purchaseToken;
  if (wasPro !== isPro()) {
    void syncBanner();
    onChange?.();
  }
  if (fullSnapshot) pendingRestore?.resolve(isPro());
}

async function start() {
  store.register([{ id: PRODUCT_ID, type: ProductType.NON_CONSUMABLE, platform: PLAY }]);
  await PurchasePlugin.addListener('setPurchases', ({ purchases }) => applyPurchases(purchases, true));
  await PurchasePlugin.addListener('purchasesUpdated', ({ purchases }) => applyPurchases(purchases, false));
  const matches = tx => tx.platform === PLAY && !tx.isPending && !tx.isConsumed &&
    tx.products.some(p => p.id === PRODUCT_ID) && isPro() && tx.purchaseId === activeToken;
  store.when().approved(tx => {
    if (matches(tx)) return tx.verify();
  }).verified(receipt => {
    if (receipt.platform === PLAY && receipt.sourceReceipt.transactions.some(matches)) {
      return receipt.finish();
    }
  });
  const errors = await store.initialize([PLAY]);
  if (errors?.length) throw new Error('Google Play Billing unavailable. Please reopen the app.');
  await App.addListener('resume', () => restore().catch(() => {}));
}

async function initialize() {
  if (!isNative()) return;
  if (!startup) {
    startup = start();
    void syncBanner();
  }
  return startup;
}

async function ready() {
  if (!isNative()) throw new Error('Google Play on Android is required.');
  let timer;
  try {
    await Promise.race([initialize(), new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error('Google Play is unavailable. Try again later.')), 15000);
    })]);
  } finally {
    clearTimeout(timer);
  }
}

async function purchase() {
  await ready();
  if (isPro()) return;
  const offer = store.get(PRODUCT_ID, PLAY)?.getOffer();
  if (!offer) throw new Error('ClinicBridge Pro is currently unavailable from Google Play.');
  const error = await offer.order();
  if (error) throw new Error(error.message || 'Purchase was not completed.');
}

async function restore() {
  await ready();
  if (pendingRestore) return pendingRestore.promise;
  // restorePurchases resolves when the query starts. The native setPurchases
  // callback delivers the actual result, including an empty list after a refund.
  let resolve, reject;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  pendingRestore = { promise, resolve };
  const timer = setTimeout(() => reject(new Error('Google Play did not respond. Try again.')), 15000);
  try {
    store.restorePurchases().then(error => {
      if (error) reject(new Error(error.message || 'Restore failed.'));
    }, reject);
    return await promise;
  } finally {
    clearTimeout(timer);
    pendingRestore = null;
  }
}

function onBack(handler) {
  if (!isNative()) return;
  App.addListener('backButton', () => {
    if (!handler()) App.minimizeApp().catch(() => {});
  }).catch(() => console.warn('Native back handler unavailable'));
}

window.ClinicBilling = Object.freeze({
  isNative, initialize, isPro, purchase, restore, onBack,
  onChange(listener) { onChange = listener; }
});
