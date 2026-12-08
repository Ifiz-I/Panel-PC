package com.panelpc.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;

public class MainActivity extends Activity {
    private WebView web;
    private SharedPreferences prefs;
    private boolean dialogOpen = false;
    private boolean failed = false;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        prefs = getSharedPreferences("panel", MODE_PRIVATE);

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0F1A1C"));
        setContentView(web);

        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.addJavascriptInterface(new Bridge(), "AndroidApp");

        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView v, String url, Bitmap icon) {
                failed = false;
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                String host = Uri.parse(prefs.getString("server", "")).getHost();
                if (host != null && host.equals(u.getHost())) {
                    return false;
                }
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) {
                    failed = true;
                    problem(getString(R.string.err_conn));
                }
            }

            @Override
            public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) {
                if (r.isForMainFrame() && e.getStatusCode() >= 400) {
                    failed = true;
                    problem(getString(R.string.err_http, e.getStatusCode()));
                }
            }
        });

        String url = prefs.getString("server", null);
        if (url == null) {
            askAddress();
        } else {
            web.loadUrl(url);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        String url = prefs.getString("server", null);
        if (failed && !dialogOpen && url != null) {
            web.loadUrl(url);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) {
            web.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        web.destroy();
        super.onDestroy();
    }

    private void askAddress() {
        if (dialogOpen || isFinishing()) {
            return;
        }
        dialogOpen = true;
        final EditText input = new EditText(this);
        input.setHint("100.x.x.x");
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(prefs.getString("server", ""));
        AlertDialog.Builder b = new AlertDialog.Builder(this)
                .setTitle(R.string.addr_title)
                .setMessage(R.string.addr_msg)
                .setView(input)
                .setCancelable(false)
                .setPositiveButton(R.string.save, (d, w) -> {
                    dialogOpen = false;
                    save(input.getText().toString());
                });
        final String current = prefs.getString("server", null);
        if (current != null) {
            b.setNegativeButton(R.string.cancel, (d, w) -> {
                dialogOpen = false;
                web.loadUrl(current);
            });
        }
        b.show();
    }

    private void save(String raw) {
        String s = raw.trim();
        if (s.isEmpty()) {
            askAddress();
            return;
        }
        if (!s.startsWith("http")) {
            s = "http://" + s;
        }
        if (!s.matches("^https?://[^/]+:\\d+(/.*)?$")) {
            s = s.replaceFirst("/+$", "") + ":8765";
        }
        prefs.edit().putString("server", s).apply();
        web.loadUrl(s);
    }

    private void problem(final String msg) {
        runOnUiThread(() -> {
            if (dialogOpen || isFinishing()) {
                return;
            }
            dialogOpen = true;
            new AlertDialog.Builder(this)
                    .setTitle(R.string.no_conn)
                    .setMessage(msg)
                    .setCancelable(false)
                    .setPositiveButton(R.string.retry, (d, w) -> {
                        dialogOpen = false;
                        web.loadUrl(prefs.getString("server", ""));
                    })
                    .setNeutralButton(R.string.open_ts, (d, w) -> {
                        dialogOpen = false;
                        openTailscale();
                    })
                    .setNegativeButton(R.string.change_addr, (d, w) -> {
                        dialogOpen = false;
                        askAddress();
                    })
                    .show();
        });
    }

    private void openTailscale() {
        try {
            Intent i = getPackageManager().getLaunchIntentForPackage("com.tailscale.ipn");
            if (i == null) {
                i = new Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=com.tailscale.ipn"));
            }
            startActivity(i);
        } catch (Exception ignored) {
        }
    }

    private class Bridge {
        @JavascriptInterface
        public void changeServer() {
            runOnUiThread(() -> askAddress());
        }
    }
}
