package com.evergreendigital.clinicbridge;

import android.os.Bundle;
import android.view.View;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowCompat;
import androidx.core.view.WindowInsetsCompat;
import com.getcapacitor.BridgeActivity;

public class MainActivity extends BridgeActivity {
    @Override
    protected void onCreate(Bundle state) {
        registerPlugin(ClinicPlay.class);
        super.onCreate(state);
        if (getBridge() == null) return;
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        View root = (View) getBridge().getWebView().getParent();
        root.setBackgroundColor(0xff0f5c63);
        ViewCompat.setOnApplyWindowInsetsListener(root, (view, window) -> {
            Insets inset = window.getInsets(WindowInsetsCompat.Type.systemBars()
                | WindowInsetsCompat.Type.displayCutout() | WindowInsetsCompat.Type.ime());
            view.setPadding(inset.left, inset.top, inset.right, inset.bottom);
            return WindowInsetsCompat.CONSUMED;
        });
        ViewCompat.requestApplyInsets(root);
    }
}
