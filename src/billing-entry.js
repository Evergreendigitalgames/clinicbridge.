import * as CdvPurchase from 'capacitor-plugin-cdv-purchase';
import { AdMob, BannerAdSize, BannerAdPosition } from '@capacitor-community/admob';

const PRODUCT_ID = 'clinicbridge_pro_unlock';
const TEST_BANNER_ID = 'ca-app-pub-3940256099942544/6300978111';
const store = CdvPurchase.store;
const nativeAndroid = () => Boolean(window.Capacitor?.isNativePlatform?.() && (window.Capacitor?.getPlatform?.() === 'android' || window.Capacitor?.platform === 'android'));
let initialized = false;

function setPro(value = true, notify = true) {
  if (value) localStorage.setItem('clinicbridge_pro_unlocked', 'true');
  if (value) AdMob.removeBanner().catch(() => {});
  if (notify) window.ClinicBridgeApp?.onProUnlocked?.();
  return Boolean(value);
}

async function showAdIfNeeded() {
  if (!nativeAndroid() || localStorage.getItem('clinicbridge_pro_unlocked') === 'true') return;
  try {
    await AdMob.initialize({ initializeForTesting: true });
    await AdMob.showBanner({ adId: TEST_BANNER_ID, adSize: BannerAdSize.BANNER, position: BannerAdPosition.BOTTOM_CENTER, margin: 0, isTesting: true });
  } catch (error) {
    console.warn('ClinicBridge test banner unavailable:', error);
  }
}

async function initialize() {
  if (initialized || !nativeAndroid()) return;
  initialized = true;
  const Platform = CdvPurchase.Platform;
  const ProductType = CdvPurchase.ProductType;
  store.register([{ id: PRODUCT_ID, type: ProductType.NON_CONSUMABLE, platform: Platform.GOOGLE_PLAY }]);
  store.when().approved(transaction => transaction.verify());
  store.when().verified(receipt => {
    setPro(true, false);
    window.ClinicBridgeApp?.onProUnlocked?.();
    receipt.finish();
  });
  await store.initialize([Platform.GOOGLE_PLAY]);
  if (store.owned?.(PRODUCT_ID)) setPro(true);
  await showAdIfNeeded();
}

async function purchase() {
  if (!nativeAndroid()) return setPro(true);
  await initialize();
  const product = store.get(PRODUCT_ID, CdvPurchase.Platform.GOOGLE_PLAY);
  const offer = product?.getOffer?.();
  if (!offer) throw new Error('ClinicBridge Pro is not available from Google Play right now.');
  return offer.order();
}

async function restore() {
  if (!nativeAndroid()) return false;
  await initialize();
  await store.restorePurchases();
  if (store.owned?.(PRODUCT_ID)) setPro(true);
  return localStorage.getItem('clinicbridge_pro_unlocked') === 'true';
}

window.ClinicBilling = { initialize, purchase, restore, setPro, isNative: nativeAndroid };
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => initialize().catch(console.warn), { once: true });
else initialize().catch(console.warn);
