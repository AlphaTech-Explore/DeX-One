package com.alphatech.dexcompanion;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;

public class IconProvider extends ContentProvider {
    private static final int ICON_SIZE = 128;

    @Override
    public boolean onCreate() {
        return true;
    }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        String pkg = uri.getLastPathSegment();
        if (pkg == null || pkg.isEmpty() || getContext() == null) {
            throw new FileNotFoundException("Missing package name");
        }

        if ("settings".equals(pkg)) {
            // The companion no longer customizes the desktop: report the fixed
            // defaults so existing desktop builds keep getting valid JSON.
            byte[] json = "{\"theme\":\"Theme_0\",\"wp_mtime\":0}"
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8);
            return pipeBytes(json);
        }

        if ("status".equals(pkg)) {
            return pipeBytes(DexStatus.json(getContext()).toString()
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }

        if ("notifications".equals(pkg)) {
            return pipeBytes(DexNotificationStore.json(getContext())
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        }

        try {
            PackageManager pm = getContext().getPackageManager();
            Drawable icon = pm.getApplicationIcon(pkg);
            Bitmap bmp = Bitmap.createBitmap(ICON_SIZE, ICON_SIZE, Bitmap.Config.ARGB_8888);
            Canvas canvas = new Canvas(bmp);
            icon.setBounds(0, 0, ICON_SIZE, ICON_SIZE);
            icon.draw(canvas);

            ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
            new Thread(() -> {
                try (FileOutputStream fos = new FileOutputStream(pipe[1].getFileDescriptor())) {
                    bmp.compress(Bitmap.CompressFormat.PNG, 100, fos);
                    fos.flush();
                } catch (IOException ignored) {
                } finally {
                    try {
                        pipe[1].close();
                    } catch (IOException ignored) {}
                }
            }).start();

            return pipe[0];
        } catch (Exception e) {
            throw new FileNotFoundException("Failed to load icon for " + pkg + ": " + e.getMessage());
        }
    }

    private ParcelFileDescriptor pipeBytes(byte[] data) throws FileNotFoundException {
        try {
            ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
            new Thread(() -> {
                try (FileOutputStream fos = new FileOutputStream(pipe[1].getFileDescriptor())) {
                    fos.write(data);
                    fos.flush();
                } catch (IOException ignored) {
                } finally {
                    try { pipe[1].close(); } catch (IOException ignored) {}
                }
            }).start();
            return pipe[0];
        } catch (IOException e) {
            throw new FileNotFoundException(e.getMessage());
        }
    }

    @Override public Cursor query(Uri u, String[] p, String s, String[] sa, String so) { return null; }
    @Override public String getType(Uri u) { return "image/png"; }
    @Override public Uri insert(Uri u, ContentValues v) { return null; }
    @Override public int delete(Uri u, String s, String[] sa) {
        // PC-server channels (via `content delete`):
        //   .../dismiss/<sbnKey|all>        cancel notification(s) on the phone
        //   .../update_notify/<base64url>   post an update notification
        try {
            java.util.List<String> updSeg = u.getPathSegments();
            if (updSeg.size() >= 2 && "update_notify".equals(updSeg.get(0)) && getContext() != null) {
                String json = new String(android.util.Base64.decode(updSeg.get(1), android.util.Base64.URL_SAFE),
                        java.nio.charset.StandardCharsets.UTF_8);
                org.json.JSONObject o = new org.json.JSONObject(json);
                DexNotificationListener.postUpdateNotification(
                        o.optString("title"), o.optString("text"), o.optString("url"));
                return 1;
            }
            java.util.List<String> seg = u.getPathSegments();
            if (seg.size() >= 2 && "dismiss".equals(seg.get(0)) && getContext() != null) {
                String key = seg.get(1);
                if ("all".equals(key)) {
                    DexNotificationListener.dismissKeys(null);
                    DexNotificationStore.clear(getContext());
                } else {
                    DexNotificationListener.dismissKeys(new String[]{key});
                    DexNotificationStore.remove(getContext(), key);
                }
                return 1;
            }
        } catch (Exception ignored) {}
        return 0;
    }
    @Override public int update(Uri u, ContentValues v, String s, String[] sa) { return 0; }
}
