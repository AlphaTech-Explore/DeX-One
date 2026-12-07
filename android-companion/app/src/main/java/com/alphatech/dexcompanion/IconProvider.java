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

        if ("wallpaper".equals(pkg)) {
            java.io.File wp = new java.io.File(getContext().getFilesDir(), "dex_wallpaper.jpg");
            if (!wp.exists()) throw new FileNotFoundException("No custom wallpaper");
            return ParcelFileDescriptor.open(wp, ParcelFileDescriptor.MODE_READ_ONLY);
        }

        if ("settings".equals(pkg)) {
            java.io.File wp = new java.io.File(getContext().getFilesDir(), "dex_wallpaper.jpg");
            long mtime = wp.exists() ? wp.lastModified() : 0L;
            java.io.File tf = new java.io.File(getContext().getFilesDir(), "dex_theme.txt");
            String theme = "Theme_0";
            if (tf.exists()) {
                try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(tf))) {
                    String line = br.readLine();
                    if (line != null && !line.trim().isEmpty()) theme = line.trim();
                } catch (IOException ignored) {}
            }
            java.io.File af = new java.io.File(getContext().getFilesDir(), "dex_accent.txt");
            String accent = "#3b289c";
            if (af.exists()) {
                try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(af))) {
                    String line = br.readLine();
                    if (line != null && !line.trim().isEmpty()) accent = line.trim();
                } catch (IOException ignored) {}
            }
            java.io.File mf = new java.io.File(getContext().getFilesDir(), "dex_wp_mode.txt");
            String wpMode = "live";
            if (mf.exists()) {
                try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(mf))) {
                    String line = br.readLine();
                    if (line != null && !line.trim().isEmpty()) wpMode = line.trim();
                } catch (IOException ignored) {}
            }
            java.io.File lf = new java.io.File(getContext().getFilesDir(), "dex_live.txt");
            String live = "";
            if (lf.exists()) {
                try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(lf))) {
                    String line = br.readLine();
                    if (line != null) live = line.trim();
                } catch (IOException ignored) {}
            }
            byte[] json = ("{\"theme\":\"" + theme + "\",\"wp_mtime\":" + mtime
                    + ",\"accent\":\"" + accent + "\",\"mode\":\"" + wpMode
                    + "\",\"live\":\"" + live.replace("\"", "") + "\"}")
                    .getBytes(java.nio.charset.StandardCharsets.UTF_8);
            try {
                ParcelFileDescriptor[] pipe = ParcelFileDescriptor.createPipe();
                new Thread(() -> {
                    try (FileOutputStream fos = new FileOutputStream(pipe[1].getFileDescriptor())) {
                        fos.write(json);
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
    @Override public int delete(Uri u, String s, String[] sa) { return 0; }
    @Override public int update(Uri u, ContentValues v, String s, String[] sa) { return 0; }
}
