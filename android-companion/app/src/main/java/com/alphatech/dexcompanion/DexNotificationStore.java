package com.alphatech.dexcompanion;

import android.app.Notification;
import android.content.Context;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.service.notification.StatusBarNotification;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileOutputStream;
import java.io.FileReader;
import java.nio.charset.StandardCharsets;

/**
 * Snapshot of posted notifications, written by DexNotificationListener and read
 * by IconProvider for the desktop shell.  Persisted so the provider still has
 * the list when it is the first component the system starts.
 */
final class DexNotificationStore {
    private static final int MAX_ITEMS = 40;
    private static final String FILE_NAME = "dex_notifications.json";
    private static JSONArray items = null;

    private DexNotificationStore() {}

    static synchronized void capture(Context ctx, StatusBarNotification sbn) {
        if (ctx == null || sbn == null) return;
        try {
            if (sbn.getPackageName() != null && sbn.getPackageName().equals(ctx.getPackageName())) return;
            Notification n = sbn.getNotification();
            if (n == null) return;
            Bundle ex = n.extras;
            String title = text(ex == null ? null : ex.getCharSequence(Notification.EXTRA_TITLE));
            String body = text(ex == null ? null : ex.getCharSequence(Notification.EXTRA_BIG_TEXT));
            if (body.isEmpty()) body = text(ex == null ? null : ex.getCharSequence(Notification.EXTRA_TEXT));
            if (body.isEmpty()) body = text(n.tickerText);
            if (title.isEmpty() && body.isEmpty()) return;

            JSONObject o = new JSONObject();
            o.put("key", sbn.getKey());
            o.put("pkg", sbn.getPackageName());
            o.put("app", appLabel(ctx, sbn.getPackageName()));
            o.put("title", title);
            o.put("text", body);
            o.put("time", sbn.getPostTime());
            o.put("ongoing", sbn.isOngoing());

            JSONArray prev = load(ctx);
            JSONArray next = new JSONArray();
            next.put(o);
            for (int i = 0; i < prev.length() && next.length() < MAX_ITEMS; i++) {
                JSONObject old = prev.optJSONObject(i);
                if (old == null) continue;
                if (sbn.getKey() != null && sbn.getKey().equals(old.optString("key"))) continue;
                next.put(old);
            }
            items = next;
            save(ctx);
        } catch (Exception ignored) {}
    }

    static synchronized void remove(Context ctx, String key) {
        if (ctx == null || key == null) return;
        try {
            JSONArray prev = load(ctx);
            JSONArray next = new JSONArray();
            for (int i = 0; i < prev.length(); i++) {
                JSONObject old = prev.optJSONObject(i);
                if (old == null) continue;
                if (key.equals(old.optString("key"))) continue;
                next.put(old);
            }
            if (next.length() == prev.length()) return;
            items = next;
            save(ctx);
        } catch (Exception ignored) {}
    }

    static synchronized void clear(Context ctx) {
        items = new JSONArray();
        save(ctx);
    }

    static synchronized int count(Context ctx) {
        return load(ctx).length();
    }

    static synchronized String json(Context ctx) {
        JSONObject o = new JSONObject();
        try {
            o.put("enabled", DexStatus.notificationsEnabled(ctx));
            o.put("items", load(ctx));
        } catch (Exception ignored) {}
        return o.toString();
    }

    private static JSONArray load(Context ctx) {
        if (items != null) return items;
        JSONArray arr = new JSONArray();
        File f = new File(ctx.getFilesDir(), FILE_NAME);
        if (f.exists()) {
            try (BufferedReader br = new BufferedReader(new FileReader(f))) {
                StringBuilder sb = new StringBuilder();
                String line;
                while ((line = br.readLine()) != null) sb.append(line);
                arr = new JSONArray(sb.toString());
            } catch (Exception ignored) {}
        }
        items = arr;
        return items;
    }

    private static void save(Context ctx) {
        if (ctx == null || items == null) return;
        try (FileOutputStream fos = new FileOutputStream(new File(ctx.getFilesDir(), FILE_NAME))) {
            fos.write(items.toString().getBytes(StandardCharsets.UTF_8));
        } catch (Exception ignored) {}
    }

    private static String appLabel(Context ctx, String pkg) {
        try {
            PackageManager pm = ctx.getPackageManager();
            return String.valueOf(pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)));
        } catch (Exception e) {
            String tail = pkg == null ? "" : pkg.substring(pkg.lastIndexOf('.') + 1);
            return tail.isEmpty() ? "App" : tail;
        }
    }

    private static String text(CharSequence cs) {
        if (cs == null) return "";
        String s = cs.toString().replace('\n', ' ').trim();
        return s.length() > 240 ? s.substring(0, 240) : s;
    }
}
