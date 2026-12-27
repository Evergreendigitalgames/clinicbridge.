package com.evergreendigital.clinicbridge;

import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import com.android.billingclient.api.*;
import com.android.billingclient.api.BillingClient.BillingResponseCode;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.Collections;
import java.util.List;

/** Only BillingClient can supply purchases. Web content cannot submit a receipt or a token. */
@CapacitorPlugin(name = "ClinicPlay")
public class ClinicPlay extends Plugin {
    private static final String SKU = "clinicbridge_pro_unlock";
    private static final String INAPP = BillingClient.ProductType.INAPP;
    private final Handler main = new Handler(Looper.getMainLooper());
    private BillingClient client;
    private PluginCall current;
    private boolean buying, launched, destroyed;
    private int epoch;
    private Runnable deadline;
    private String price;

    @PluginMethod public void restore(PluginCall call) { main.post(() -> start(call, false)); }
    @PluginMethod public void purchase(PluginCall call) { main.post(() -> start(call, true)); }

    private void start(PluginCall call, boolean buy) {
        if (current != null || destroyed) {
            call.reject("Google Play is busy. Try again shortly.");
            return;
        }
        current = call;
        buying = buy;
        launched = false;
        int request = ++epoch;
        armTimeout(20000);
        try {
            if (client != null && client.isReady()) {
                inventory(request);
                return;
            }
            if (client != null) client.endConnection();
            BillingClient connection = BillingClient.newBuilder(getContext())
                .setListener((result, items) -> main.post(() -> updated(result, items)))
                .enablePendingPurchases(PendingPurchasesParams.newBuilder().enableOneTimeProducts().build())
                .enableAutoServiceReconnection().build();
            client = connection;
            connection.startConnection(new BillingClientStateListener() {
                public void onBillingSetupFinished(BillingResult result) {
                    main.post(() -> {
                        if (!active(request)) return;
                        if (ok(result)) inventory(request);
                        else finish("unavailable");
                    });
                }
                public void onBillingServiceDisconnected() {
                    main.post(() -> {
                        if (client == connection && current != null && !launched) finish("unavailable");
                    });
                }
            });
        } catch (RuntimeException ex) { finish("unavailable"); }
    }

    private boolean active(int request) { return !destroyed && current != null && epoch == request; }
    private static boolean ok(BillingResult result) { return result.getResponseCode() == BillingResponseCode.OK; }

    private void armTimeout(int ms) {
        if (deadline != null) main.removeCallbacks(deadline);
        deadline = () -> finish("timeout");
        main.postDelayed(deadline, ms);
    }

    private void finish(String status) {
        if (deadline != null) main.removeCallbacks(deadline);
        JSObject reply = new JSObject();
        reply.put("status", status);
        if (price != null) reply.put("price", price);
        PluginCall call = current;
        current = null;
        launched = false;
        ++epoch;
        if (call != null) call.resolve(reply);
        else if (!destroyed) notifyListeners("ownership", reply);
    }

    private void inventory(int request) {
        client.queryPurchasesAsync(QueryPurchasesParams.newBuilder().setProductType(INAPP).build(),
            (result, items) -> main.post(() -> {
                if (!active(request)) return;
                if (!ok(result)) { finish("unavailable"); return; }
                if (process(items)) return;
                if (buying) checkout(request);
                else finish("absent");
            }));
    }

    private boolean valid(Purchase item) {
        try {
            return getContext().getPackageName().equals(item.getPackageName())
                && !item.getPurchaseToken().isEmpty()
                && ReceiptVerifier.verify(Base64.decode(ReceiptVerifier.PUBLIC_KEY, Base64.DEFAULT),
                    item.getOriginalJson(), Base64.decode(item.getSignature(), Base64.DEFAULT));
        } catch (RuntimeException invalid) { return false; }
    }

    private boolean process(List<Purchase> items) {
        boolean pending = false;
        for (Purchase item : items) {
            if (!item.getProducts().contains(SKU)) continue;
            if (item.getPurchaseState() == Purchase.PurchaseState.PENDING) { pending = true; continue; }
            if (item.getPurchaseState() != Purchase.PurchaseState.PURCHASED || !valid(item)) {
                finish("invalid");
                return true;
            }
            // This is a non-consumable. Never consume it. Retry failed acknowledgement on restore.
            if (item.isAcknowledged()) finish("owned");
            else {
                final int request = ++epoch;
                armTimeout(20000);
                client.acknowledgePurchase(AcknowledgePurchaseParams.newBuilder()
                    .setPurchaseToken(item.getPurchaseToken()).build(), result -> main.post(() -> {
                        if (destroyed || request != epoch) return;
                        finish(ok(result) ? "owned" : "ackRetry");
                    }));
            }
            return true;
        }
        if (pending) finish("pending");
        return pending;
    }

    private void updated(BillingResult result, List<Purchase> items) {
        if (destroyed) return;
        if (ok(result) && items != null) {
            if (items.stream().anyMatch(item -> item.getProducts().contains(SKU))) {
                ++epoch; // Invalidate a racing inventory response.
                process(items);
                return;
            }
        }
        if (!launched) return;
        if (result.getResponseCode() == BillingResponseCode.USER_CANCELED) finish("cancelled");
        else if (result.getResponseCode() == BillingResponseCode.ITEM_ALREADY_OWNED) {
            launched = buying = false;
            armTimeout(20000);
            inventory(++epoch);
        } else finish("unavailable");
    }

    private void checkout(int request) {
        QueryProductDetailsParams.Product product = QueryProductDetailsParams.Product.newBuilder()
            .setProductId(SKU).setProductType(INAPP).build();
        client.queryProductDetailsAsync(QueryProductDetailsParams.newBuilder()
            .setProductList(Collections.singletonList(product)).build(), (result, details) -> main.post(() -> {
                if (!active(request)) return;
                if (!ok(result) || details.getProductDetailsList().isEmpty()) { finish("unavailable"); return; }
                ProductDetails item = details.getProductDetailsList().get(0);
                ProductDetails.OneTimePurchaseOfferDetails offer = item.getOneTimePurchaseOfferDetails();
                if (offer == null || !SKU.equals(item.getProductId())) { finish("unavailable"); return; }
                price = offer.getFormattedPrice();
                BillingFlowParams.ProductDetailsParams.Builder params =
                    BillingFlowParams.ProductDetailsParams.newBuilder().setProductDetails(item);
                String token = offer.getOfferToken();
                if (token != null && !token.isEmpty()) params.setOfferToken(token);
                if (getActivity() == null || getActivity().isFinishing()) { finish("unavailable"); return; }
                launched = true;
                armTimeout(180000);
                try {
                    BillingResult launch = client.launchBillingFlow(getActivity(), BillingFlowParams.newBuilder()
                        .setProductDetailsParamsList(Collections.singletonList(params.build())).build());
                    if (!ok(launch)) updated(launch, null);
                } catch (RuntimeException ex) { finish("unavailable"); }
            }));
    }

    @Override protected void handleOnDestroy() {
        destroyed = true;
        main.removeCallbacksAndMessages(null);
        if (client != null) client.endConnection();
        current = null;
    }
}
