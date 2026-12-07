package com.alphatech.dexcompanion;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.os.Build;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;

public class UpdateManager {
    private static final String BASE = "http://127.0.0.1:8765";
    private static volatile boolean running = false;

    public static void checkAndInstall(Activity activity, boolean silent) {
        if (running) return;
        running = true;
        new Thread(() -> {
            try {
                JSONObject info = fetchJson(BASE + "/api/companion_version");
                int installed = installedVersionCode(activity);
                int apkCode = info.optInt("apkVersionCode", 0);
                boolean available = info.optBoolean("updateAvailable", apkCode > installed);
                if (!available) {
                    if (!silent) toast(activity, "DeX One is up to date");
                    return;
                }

                if (!silent) {
                    toast(activity, "Downloading update v" + info.optString("apkVersionName", ""));
                }
                File apk = new File(activity.getCacheDir(), "dex-one-update.apk");
                download(BASE + "/api/companion_apk", apk, info.optString("sha256", ""));
                install(activity, apk);
                toast(activity, "Update downloaded \u2014 confirm install");
            } catch (Exception e) {
                if (!silent) toast(activity, "Update check failed: " + shortMsg(e));
            } finally {
                running = false;
            }
        }, "dex-one-updater").start();
    }

    private static JSONObject fetchJson(String urlStr) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(urlStr).openConnection();
        c.setConnectTimeout(2500);
        c.setReadTimeout(5000);
        c.setRequestProperty("Accept", "application/json");
        try (BufferedReader br = new BufferedReader(
                new InputStreamReader(c.getInputStream(), "UTF-8"))) {
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = br.readLine()) != null) sb.append(line);
            return new JSONObject(sb.toString());
        } finally {
            c.disconnect();
        }
    }

    private static void download(String urlStr, File dest, String expectedSha) throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(urlStr).openConnection();
        c.setConnectTimeout(4000);
        c.setReadTimeout(30000);
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        try (InputStream in = c.getInputStream();
             FileOutputStream out = new FileOutputStream(dest)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
                md.update(buf, 0, n);
            }
        } finally {
            c.disconnect();
        }
        if (expectedSha != null && !expectedSha.isEmpty()) {
            StringBuilder hex = new StringBuilder();
            for (byte b : md.digest()) hex.append(String.format("%02x", b));
            if (!hex.toString().equalsIgnoreCase(expectedSha)) {
                dest.delete();
                throw new Exception("checksum mismatch");
            }
        }
    }

    private static void install(Activity activity, File apk) throws Exception {
        PackageInstaller installer = activity.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params =
                new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(activity.getPackageName());
        int sessionId = installer.createSession(params);
        PackageInstaller.Session session = installer.openSession(sessionId);
        try (OutputStream out = session.openWrite("dex-one.apk", 0, apk.length());
             InputStream in = new FileInputStream(apk)) {
            byte[] buf = new byte[65536];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
            out.flush();
            session.fsync(out);
        }

        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 31) flags |= PendingIntent.FLAG_MUTABLE;
        Intent result = new Intent(activity, InstallResultReceiver.class);
        PendingIntent pending = PendingIntent.getBroadcast(activity, 42, result, flags);
        session.commit(pending.getIntentSender());
        session.close();
    }

    static int installedVersionCode(Context ctx) {
        try {
            PackageInfo pi = ctx.getPackageManager().getPackageInfo(ctx.getPackageName(), 0);
            return Build.VERSION.SDK_INT >= 28 ? (int) pi.getLongVersionCode() : pi.versionCode;
        } catch (Exception e) {
            return 0;
        }
    }

    private static String shortMsg(Exception e) {
        String m = e.getMessage();
        return m == null ? e.getClass().getSimpleName() : m;
    }

    private static void toast(final Activity activity, final String message) {
        activity.runOnUiThread(() ->
                Toast.makeText(activity, message, Toast.LENGTH_SHORT).show());
    }
}
