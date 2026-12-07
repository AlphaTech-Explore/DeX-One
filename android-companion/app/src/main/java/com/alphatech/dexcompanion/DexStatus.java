package com.alphatech.dexcompanion;

import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.provider.Settings;
import android.telephony.TelephonyManager;

import org.json.JSONObject;

import java.util.Enumeration;
import java.util.Locale;
import java.net.NetworkInterface;

/**
 * Live device state for the desktop Quick Settings tiles.  Adb can only read the
 * "enabled" flags out of settings, so the companion reports what is actually
 * connected (and whether the hotspot is really up) instead.
 */
final class DexStatus {
    private DexStatus() {}

    static boolean dataEnabled(Context c) {
        try {
            return Settings.Global.getInt(c.getContentResolver(), "mobile_data", 1) == 1;
        } catch (Exception e) {
            return false;
        }
    }

    static boolean wifiEnabled(Context c) {
        try {
            return Settings.Global.getInt(c.getContentResolver(), "wifi_on", 1) != 0;
        } catch (Exception e) {
            return false;
        }
    }

    static boolean bluetoothEnabled(Context c) {
        try {
            return Settings.Global.getInt(c.getContentResolver(), "bluetooth_on", 0) != 0;
        } catch (Exception e) {
            return false;
        }
    }

    static boolean mobileConnected(Context c) {
        try {
            ConnectivityManager cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return false;
            Network net = cm.getActiveNetwork();
            if (net == null) return false;
            NetworkCapabilities caps = cm.getNetworkCapabilities(net);
            return caps != null && caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR);
        } catch (Exception e) {
            return false;
        }
    }

    /** Radio generation label ("5G", "LTE", …) for the tile subtitle. */
    static String cellLabel(Context c) {
        try {
            TelephonyManager tm = (TelephonyManager) c.getSystemService(Context.TELEPHONY_SERVICE);
            if (tm != null) {
                switch (tm.getDataNetworkType()) {
                    case 20: return "5G";   // NETWORK_TYPE_NR
                    case 13: return "LTE";  // NETWORK_TYPE_LTE
                    case 14:                // NETWORK_TYPE_EHRPD
                    case 12:                // NETWORK_TYPE_EVDO_B
                    case 15: return "3G";   // NETWORK_TYPE_HSPAP
                    case 10:                // NETWORK_TYPE_HSPA
                    case 8:                 // NETWORK_TYPE_HSDPA
                    case 9:                 // NETWORK_TYPE_HSUPA
                    case 3: return "3G";    // NETWORK_TYPE_UMTS
                    case 2:                 // NETWORK_TYPE_EDGE
                    case 1: return "2G";    // NETWORK_TYPE_GPRS
                    default: break;
                }
            }
        } catch (Exception ignored) {}
        return "Mobile data";
    }

    /**
     * Wi-Fi hotspot state.  Android keeps the access point behind a hidden API,
     * so the soft-AP interfaces are the reliable public signal — they only exist
     * while tethering is running.  Reflection is a best-effort extra.
     */
    static boolean hotspotOn(Context c) {
        // Public API: the soft AP configuration is only returned while the access
        // point runs, which also catches APs bridged onto wlan0 (no ap0 device).
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            try {
                android.net.wifi.WifiManager wm = (android.net.wifi.WifiManager)
                        c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wm != null) {
                    // Hidden from the public SDK, so reach it reflectively.
                    java.lang.reflect.Method m =
                            android.net.wifi.WifiManager.class.getMethod("getSoftApConfiguration");
                    if (m.invoke(wm) != null) return true;
                }
            } catch (Throwable ignored) {}
        }
        try {
            Enumeration<NetworkInterface> en = NetworkInterface.getNetworkInterfaces();
            while (en != null && en.hasMoreElements()) {
                NetworkInterface ni = en.nextElement();
                String name = ni.getName();
                if (name == null) continue;
                String lower = name.toLowerCase(Locale.US);
                boolean ap = lower.startsWith("ap") || lower.equals("wlan1") || lower.equals("swlan0")
                        || lower.startsWith("softap");
                if (ap && !lower.startsWith("apn") && ni.isUp()) return true;
            }
        } catch (Exception ignored) {}
        try {
            android.net.wifi.WifiManager wm =
                    (android.net.wifi.WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm != null) {
                java.lang.reflect.Method m = android.net.wifi.WifiManager.class.getMethod("isWifiApEnabled");
                Object r = m.invoke(wm);
                if (r instanceof Boolean) return (Boolean) r;
            }
        } catch (Throwable ignored) {}
        return false;
    }

    static boolean notificationsEnabled(Context c) {
        try {
            String flat = Settings.Secure.getString(c.getContentResolver(), "enabled_notification_listeners");
            return flat != null && flat.contains(c.getPackageName());
        } catch (Exception e) {
            return false;
        }
    }

    static JSONObject json(Context c) {
        JSONObject o = new JSONObject();
        try {
            boolean data = dataEnabled(c);
            boolean dataUp = data && mobileConnected(c);
            String gen = cellLabel(c);
            // "Mobile data" means the radio type could not be read, so keep it short.
            String detail = "Mobile data".equals(gen) ? "On" : "On \u00b7 " + gen;
            String label = !data ? "Off" : (dataUp ? detail : "On");
            o.put("ok", true);
            o.put("wifi", wifiEnabled(c));
            o.put("data", data);
            o.put("data_connected", dataUp);
            o.put("data_label", label);
            o.put("bluetooth", bluetoothEnabled(c));
            o.put("hotspot", hotspotOn(c));
            o.put("notifications_enabled", notificationsEnabled(c));
            o.put("notifications", DexNotificationStore.count(c));
            o.put("source", "companion");
        } catch (Exception e) {
            try {
                o.put("ok", false);
                o.put("error", String.valueOf(e.getMessage()));
            } catch (Exception ignored) {}
        }
        return o;
    }
}
