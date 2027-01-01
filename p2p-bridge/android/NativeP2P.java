package com.artcraft.effectcraft;

import android.content.Context;
import android.net.wifi.WifiManager;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * Starts the optional encrypted libp2p node without blocking the editor's
 * Activity creation or running recovery work on the main thread.
 */
final class NativeP2P {
    private static final String TAG = "EffectCraftP2P";
    private static final long WATCHDOG_INTERVAL_MS = 30_000L;
    private static final Handler watchdogHandler = new Handler(Looper.getMainLooper());
    private static final ExecutorService worker = Executors.newSingleThreadExecutor(runnable -> {
        Thread thread = new Thread(runnable, "Ae-P2P-Worker");
        thread.setDaemon(true);
        return thread;
    });
    private static final AtomicBoolean startupAttempted = new AtomicBoolean(false);
    private static final AtomicBoolean recoveryQueued = new AtomicBoolean(false);

    private static volatile Context applicationContext;
    private static volatile boolean libraryLoaded;
    private static volatile boolean watchdogScheduled;
    private static WifiManager.MulticastLock multicastLock;

    private static final Runnable nodeWatchdog = new Runnable() {
        @Override public void run() {
            Context context = applicationContext;
            if (context != null && libraryLoaded && recoveryQueued.compareAndSet(false, true)) {
                worker.execute(() -> {
                    try {
                        String snapshot = nativeStatus();
                        boolean stopped = snapshot == null
                            || snapshot.contains("\\"started\\":false")
                            || snapshot.contains("\\"status\\":\\"transport_error\\"")
                            || snapshot.contains("\\"status\\":\\"runtime_error\\"")
                            || snapshot.contains("\\"status\\":\\"thread_error\\"")
                            || snapshot.contains("\\"status\\":\\"rpc_proxy_error\\"")
                            || snapshot.contains("\\"status\\":\\"command_channel_closed\\"");
                        if (stopped) {
                            String result = nativeStartClient(context.getFilesDir().getAbsolutePath());
                            Log.w(TAG, "P2P recovery: " + result + "; previous status: " + snapshot);
                        }
                    } catch (Throwable error) {
                        Log.e(TAG, "P2P watchdog check failed; editor remains available", error);
                    } finally {
                        recoveryQueued.set(false);
                    }
                });
            }
            watchdogHandler.postDelayed(this, WATCHDOG_INTERVAL_MS);
        }
    };

    private NativeP2P() {}

    private static native String nativeStartClient(String filesDirectory);
    private static native String nativeStatus();

    private static synchronized boolean loadNativeLibrary() {
        if (libraryLoaded) return true;
        try {
            System.loadLibrary("effectcraft_p2p");
            libraryLoaded = true;
            return true;
        } catch (Throwable error) {
            Log.e(TAG, "Optional P2P native library unavailable; continuing without P2P", error);
            return false;
        }
    }

    static void start(Context context) {
        if (context == null) return;
        applicationContext = context.getApplicationContext();
        if (!startupQueued.compareAndSet(false, true)) return;

        // The caller is the launch Activity. Keep library loading, Wi-Fi setup,
        // JNI startup and any native thread creation off the UI thread.
        worker.execute(() -> {
            try {
                if (!loadNativeLibrary()) return;

                Context app = applicationContext;
                if (app == null) return;
                WifiManager wifi = (WifiManager) app.getSystemService(Context.WIFI_SERVICE);
                if (wifi != null && (multicastLock == null || !multicastLock.isHeld())) {
                    multicastLock = wifi.createMulticastLock("EffectCraft-P2P-mDNS");
                    multicastLock.setReferenceCounted(false);
                    multicastLock.acquire();
                }

                String result = nativeStartClient(app.getFilesDir().getAbsolutePath());
                Log.i(TAG, "P2P node start: " + result);
                if (!watchdogScheduled) {
                    watchdogScheduled = true;
                    watchdogHandler.postDelayed(nodeWatchdog, WATCHDOG_INTERVAL_MS);
                }
            } catch (Throwable error) {
                // P2P is optional: a failure must never terminate local editing.
                Log.e(TAG, "P2P unavailable; local editing remains available", error);
            } finally {
                startupQueued.set(false);
            }
        });
    }

    static String status() {
        if (!libraryLoaded) {
            return "{\\"started\\":false,\\"status\\":\\"unavailable\\"}";
        }
        try {
            return nativeStatus();
        } catch (Throwable error) {
            return "{\\"started\\":false,\\"status\\":\\"unavailable\\"}";
        }
    }
}
