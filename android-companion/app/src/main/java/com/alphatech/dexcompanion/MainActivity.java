package com.alphatech.dexcompanion;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewOutlineProvider;
import android.view.WindowInsets;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends Activity {
    private static final int REQ_PICK_WALLPAPER = 101;
    private static final String BASE = "http://127.0.0.1:8765";

    private static final int C_TEXT = Color.parseColor("#17181C");
    private static final int C_MUTED = Color.parseColor("#6B7280");
    private static final int C_BORDER = Color.parseColor("#E7E9EE");
    private static final int C_GREEN = Color.parseColor("#15803D");
    private static final int C_PILL = Color.parseColor("#DCFCE7");

    private static final int[] WP_ART = {
            R.drawable.wp_night, R.drawable.wp_dunes, R.drawable.wp_lake,
            R.drawable.wp_geo, R.drawable.wp_coast, R.drawable.wp_leaves
    };
    private static final String[] WP_NAMES = {
            "Midnight Sky", "Desert Dunes", "Alpine Lake",
            "Peach Geometry", "Ocean Coast", "Botanical"
    };

    private static final String[] ACCENTS = {
            "#2563EB", "#7C3AED", "#059669", "#E11D48", "#D97706", "#0891B2"
    };
    private static final String[] ACCENT_NAMES = {
            "Pixel Blue", "Royal Violet", "Emerald", "Rose", "Amber", "Cyan"
    };

    private int activeTab = 0;
    private LinearLayout contentHost;
    private final LinearLayout[] navItems = new LinearLayout[4];
    private final ImageView[] navIcons = new ImageView[4];
    private final TextView[] navLabels = new TextView[4];

    private final ArrayList<Wallpaper> wallpapers = new ArrayList<>();
    private final Map<String, Bitmap> thumbCache = new HashMap<>();
    private final ExecutorService pool = Executors.newFixedThreadPool(3);
    private final Handler ui = new Handler(Looper.getMainLooper());
    private String selectedKey = "b:0";
    private boolean remoteLoaded = false;

    private static class Wallpaper {
        int kind;          // 0 bundled, 1 remote image, 2 live video
        int index;
        int resId;
        String name;
        String file;
        long mtime;

        String key() {
            return kind == 0 ? "b:" + index : (kind == 2 ? "l:" : "i:") + file;
        }
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setupWindow();

        selectedKey = readText("dex_wp_sel.txt", "b:0");
        for (int i = 0; i < WP_ART.length; i++) {
            Wallpaper w = new Wallpaper();
            w.kind = 0;
            w.index = i;
            w.resId = WP_ART[i];
            w.name = WP_NAMES[i];
            wallpapers.add(w);
        }

        FrameLayout root = new FrameLayout(this);
        root.setBackground(new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.WHITE, Color.parseColor("#FDFDFE")}));

        final LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        root.addView(column, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        column.addView(buildHeader());

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        scroll.setVerticalScrollBarEnabled(false);
        column.addView(scroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        contentHost = new LinearLayout(this);
        contentHost.setOrientation(LinearLayout.VERTICAL);
        contentHost.setPadding(0, dp(12), 0, dp(16));
        scroll.addView(contentHost, new ScrollView.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        column.addView(buildNavBar());

        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int top;
            int bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars());
                top = bars.top;
                bottom = bars.bottom;
            } else {
                top = insets.getSystemWindowInsetTop();
                bottom = insets.getSystemWindowInsetBottom();
            }
            column.setPadding(dp(32), top + dp(26), dp(32), bottom + dp(12));
            return insets;
        });
        root.requestApplyInsets();

        setContentView(root);
        switchTab(0);
        loadRemoteWallpapers();

        root.postDelayed(() -> UpdateManager.checkAndInstall(this, true), 1600);
    }

    private void setupWindow() {
        getWindow().setStatusBarColor(Color.TRANSPARENT);
        getWindow().setNavigationBarColor(Color.TRANSPARENT);
        int flags = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
        if (Build.VERSION.SDK_INT >= 26) {
            flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        }
        getWindow().getDecorView().setSystemUiVisibility(flags);
    }

    private View buildHeader() {
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);

        ImageView logo = new ImageView(this);
        logo.setImageResource(R.mipmap.ic_launcher);
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);
        logo.setContentDescription("DeX One");
        header.addView(logo, new LinearLayout.LayoutParams(dp(54), dp(54)));

        LinearLayout titleCol = new LinearLayout(this);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        titleCol.setPadding(dp(16), 0, dp(8), 0);
        titleCol.setLayoutParams(new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView title = new TextView(this);
        title.setText("DeX One");
        title.setTextColor(C_TEXT);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 28);
        title.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        title.setIncludeFontPadding(false);
        title.setLetterSpacing(-0.02f);

        TextView sub = new TextView(this);
        sub.setText("Mobile Companion");
        sub.setTextColor(C_MUTED);
        sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.5f);
        sub.setIncludeFontPadding(false);
        sub.setPadding(0, dp(2), 0, 0);

        titleCol.addView(title);
        titleCol.addView(sub);

        LinearLayout pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(9), dp(4), dp(10), dp(4));
        GradientDrawable pillBg = new GradientDrawable();
        pillBg.setColor(C_PILL);
        pillBg.setCornerRadius(dp(40));
        pill.setBackground(pillBg);

        View dot = new View(this);
        GradientDrawable dotBg = new GradientDrawable();
        dotBg.setShape(GradientDrawable.OVAL);
        dotBg.setColor(Color.parseColor("#22C55E"));
        dot.setBackground(dotBg);
        LinearLayout.LayoutParams dotLp = new LinearLayout.LayoutParams(dp(6), dp(6));
        dotLp.rightMargin = dp(6);
        pill.addView(dot, dotLp);

        TextView pillText = new TextView(this);
        pillText.setText("Bridge Active");
        pillText.setTextColor(C_GREEN);
        pillText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        pillText.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        pillText.setIncludeFontPadding(false);
        pill.addView(pillText);

        header.addView(titleCol);
        header.addView(pill);
        return header;
    }

    private View buildNavBar() {
        LinearLayout nav = new LinearLayout(this);
        nav.setOrientation(LinearLayout.HORIZONTAL);
        nav.setGravity(Gravity.CENTER);
        nav.setPadding(dp(6), dp(6), dp(6), dp(6));
        GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.parseColor("#F7F8FA"), Color.parseColor("#EDEFF3")});
        bg.setCornerRadius(dp(30));
        bg.setStroke(dp(1), Color.parseColor("#DDE1E7"));
        nav.setBackground(bg);
        nav.setElevation(dp(8));
        nav.setOutlineProvider(ViewOutlineProvider.BACKGROUND);
        nav.setClipToOutline(false);
        LinearLayout.LayoutParams navLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(58));
        navLp.topMargin = dp(12);
        nav.setLayoutParams(navLp);

        String[] labels = {"Home", "Wallpaper", "Theme", "Settings"};
        int[] icons = {R.drawable.ic_home, R.drawable.ic_wallpaper,
                R.drawable.ic_theme, R.drawable.ic_settings};

        for (int i = 0; i < 4; i++) {
            final int idx = i;
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setGravity(Gravity.CENTER);
            item.setLayoutParams(new LinearLayout.LayoutParams(0,
                    ViewGroup.LayoutParams.MATCH_PARENT, 1f));

            ImageView ico = new ImageView(this);
            ico.setImageResource(icons[i]);
            ico.setLayoutParams(new LinearLayout.LayoutParams(dp(23), dp(23)));

            TextView lbl = new TextView(this);
            lbl.setText(labels[i]);
            lbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
            lbl.setIncludeFontPadding(false);
            lbl.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams lblLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            lblLp.topMargin = dp(4);
            lbl.setLayoutParams(lblLp);

            item.addView(ico);
            item.addView(lbl);
            item.setOnClickListener(v -> switchTab(idx));
            nav.addView(item);
            navItems[i] = item;
            navIcons[i] = ico;
            navLabels[i] = lbl;
        }
        return nav;
    }

    private void switchTab(int idx) {
        activeTab = idx;
        for (int i = 0; i < 4; i++) {
            boolean sel = i == idx;
            int col = sel ? C_TEXT : C_MUTED;
            navIcons[i].setColorFilter(col);
            navLabels[i].setTextColor(col);
            navLabels[i].setTypeface(Typeface.create("sans-serif",
                    sel ? Typeface.BOLD : Typeface.NORMAL));
        }
        contentHost.removeAllViews();
        View card;
        if (idx == 0) card = buildHomeCard();
        else if (idx == 1) card = buildWallpaperCard();
        else if (idx == 2) card = buildThemeCard();
        else card = buildSettingsCard();
        contentHost.addView(card);
    }

    private LinearLayout makeCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(dp(24), dp(22), dp(24), dp(24));
        GradientDrawable bg = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.parseColor("#FBFCFD"), Color.parseColor("#F5F7FA")});
        bg.setCornerRadius(dp(26));
        bg.setStroke(dp(1), C_BORDER);
        card.setBackground(bg);
        card.setElevation(dp(8));
        card.setOutlineProvider(ViewOutlineProvider.BACKGROUND);
        card.setClipToOutline(false);
        card.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        return card;
    }

    private TextView cardTitle(String text) {
        TextView h = new TextView(this);
        h.setText(text);
        h.setTextColor(C_TEXT);
        h.setTextSize(TypedValue.COMPLEX_UNIT_SP, 27);
        h.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        h.setIncludeFontPadding(false);
        h.setLetterSpacing(-0.02f);
        return h;
    }

    private View buildHomeCard() {
        LinearLayout card = makeCard();

        SquareImageView preview = new SquareImageView(this);
        preview.setScaleType(ImageView.ScaleType.CENTER_CROP);
        preview.setBackground(roundBg(Color.parseColor("#E8EEF3"), 20, 0, 0));
        preview.setClipToOutline(true);
        preview.setOutlineProvider(roundOutline(20));
        preview.setImageBitmap(loadCurrentWallpaper());
        card.addView(preview, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        bindLivePreview(preview);

        LinearLayout btn = new LinearLayout(this);
        btn.setOrientation(LinearLayout.HORIZONTAL);
        btn.setGravity(Gravity.CENTER);
        btn.setClickable(true);
        btn.setFocusable(true);
        GradientDrawable btnBg = new GradientDrawable();
        btnBg.setColor(Color.parseColor("#FCFDFE"));
        btnBg.setCornerRadius(dp(15));
        btnBg.setStroke(dp(1), Color.parseColor("#B9CBEB"));
        btn.setBackground(btnBg);
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(50));
        btnLp.topMargin = dp(24);
        card.addView(btn, btnLp);

        ImageView spark = new ImageView(this);
        spark.setImageResource(R.drawable.ic_sparkle);
        LinearLayout.LayoutParams sparkLp = new LinearLayout.LayoutParams(dp(22), dp(22));
        sparkLp.rightMargin = dp(9);
        btn.addView(spark, sparkLp);

        TextView btnText = new TextView(this);
        btnText.setText("Choose Wallpaper");
        btnText.setTextColor(C_TEXT);
        btnText.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        btnText.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        btnText.setIncludeFontPadding(false);
        btn.addView(btnText);

        btn.setOnClickListener(v -> switchTab(1));
        return card;
    }

    private View buildWallpaperCard() {
        LinearLayout card = makeCard();
        TextView h = cardTitle("Wallpaper");
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hLp.bottomMargin = dp(18);
        card.addView(h, hLp);

        int screenW = getResources().getDisplayMetrics().widthPixels;
        int contentW = screenW - dp(64) - dp(48);
        int gap = dp(26);
        int tile = Math.max(dp(96), (contentW - gap) / 2);

        int rows = (wallpapers.size() + 1) / 2;
        for (int row = 0; row < rows; row++) {
            LinearLayout line = new LinearLayout(this);
            line.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout.LayoutParams lineLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            if (row < rows - 1) lineLp.bottomMargin = dp(18);
            card.addView(line, lineLp);

            for (int col = 0; col < 2; col++) {
                int idx = row * 2 + col;
                if (idx >= wallpapers.size()) {
                    line.addView(new View(this), new LinearLayout.LayoutParams(tile, tile));
                } else {
                    line.addView(buildWallpaperTile(wallpapers.get(idx), tile),
                            new LinearLayout.LayoutParams(tile, tile));
                }
                if (col == 0) {
                    View spacer = new View(this);
                    line.addView(spacer, new LinearLayout.LayoutParams(gap, 1));
                }
            }
        }

        View bottomSpace = new View(this);
        card.addView(bottomSpace, new LinearLayout.LayoutParams(1, dp(56)));
        return card;
    }

    private View buildWallpaperTile(Wallpaper wp, int size) {
        boolean selected = wp.key().equals(selectedKey);
        FrameLayout holder = new FrameLayout(this);
        if (selected) {
            GradientDrawable outer = new GradientDrawable();
            outer.setColor(Color.parseColor("#101114"));
            outer.setCornerRadius(dp(20));
            holder.setBackground(outer);
            holder.setPadding(dp(3), dp(3), dp(3), dp(3));
        }

        final ImageView img = new ImageView(this);
        img.setScaleType(ImageView.ScaleType.CENTER_CROP);
        img.setClipToOutline(true);
        img.setOutlineProvider(roundOutline(17));
        img.setBackground(roundBg(Color.parseColor("#E8EEF3"), 17, 0, 0));
        holder.addView(img, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        bindThumb(img, wp);

        if (wp.kind == 2) {
            TextView badge = new TextView(this);
            badge.setText("LIVE");
            badge.setTextColor(Color.WHITE);
            badge.setTextSize(TypedValue.COMPLEX_UNIT_SP, 8.5f);
            badge.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
            badge.setIncludeFontPadding(false);
            badge.setPadding(dp(6), dp(3), dp(6), dp(3));
            GradientDrawable bbg = new GradientDrawable();
            bbg.setColor(Color.parseColor("#B3121418"));
            bbg.setCornerRadius(dp(20));
            badge.setBackground(bbg);
            FrameLayout.LayoutParams blp = new FrameLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            blp.gravity = Gravity.TOP | Gravity.END;
            blp.topMargin = dp(8);
            blp.rightMargin = dp(8);
            holder.addView(badge, blp);
        }

        holder.setOnClickListener(v -> applyWallpaper(wp));
        holder.setContentDescription(wp.name);
        return holder;
    }

    private void applyWallpaper(Wallpaper wp) {
        selectedKey = wp.key();
        writeText("dex_wp_sel.txt", selectedKey);

        if (wp.kind == 2) {
            writeText("dex_wp_mode.txt", "live");
            writeText("dex_live.txt", wp.file);
            Toast.makeText(this, wp.name + " applied", Toast.LENGTH_SHORT).show();
            switchTab(1);
            return;
        }

        if (wp.kind == 0) {
            Bitmap bmp = decodeResource(wp.resId, 1400);
            saveStaticWallpaper(bmp, wp.name);
            switchTab(1);
            return;
        }

        final Wallpaper target = wp;
        Toast.makeText(this, "Applying " + wp.name + "\u2026", Toast.LENGTH_SHORT).show();
        pool.execute(() -> {
            Bitmap bmp = downloadBitmap(BASE + "/wallpapers/" + Uri.encode(target.file));
            ui.post(() -> {
                saveStaticWallpaper(bmp, target.name);
                switchTab(1);
            });
        });
    }

    private void saveStaticWallpaper(Bitmap bmp, String name) {
        if (bmp == null) {
            Toast.makeText(this, "Could not load wallpaper", Toast.LENGTH_SHORT).show();
            return;
        }
        try (FileOutputStream fos = new FileOutputStream(
                new File(getFilesDir(), "dex_wallpaper.jpg"))) {
            bmp.compress(Bitmap.CompressFormat.JPEG, 92, fos);
        } catch (Exception ignored) {}
        writeText("dex_wp_mode.txt", "static");
        Toast.makeText(this, name + " applied", Toast.LENGTH_SHORT).show();
    }

    private void bindThumb(final ImageView img, final Wallpaper wp) {
        final String key = wp.key();
        Bitmap cached = thumbCache.get(key);
        if (cached != null) {
            img.setImageBitmap(cached);
            return;
        }
        img.setTag(key);
        pool.execute(() -> {
            Bitmap b = loadThumb(wp);
            if (b == null) return;
            synchronized (thumbCache) {
                thumbCache.put(key, b);
            }
            ui.post(() -> {
                if (key.equals(img.getTag())) img.setImageBitmap(b);
            });
        });
    }

    private Bitmap loadThumb(Wallpaper wp) {
        try {
            Bitmap b;
            if (wp.kind == 0) {
                b = decodeResource(wp.resId, 560);
            } else if (wp.kind == 1) {
                b = downloadBitmap(BASE + "/wallpapers/" + Uri.encode(wp.file));
            } else {
                File cache = new File(getCacheDir(), "dexwp_" + safeName(wp.file) + ".jpg");
                if (cache.exists() && cache.lastModified() >= wp.mtime) {
                    b = decodeFile(cache, 640);
                } else {
                    b = videoFrame(BASE + "/wallpapers/" + Uri.encode(wp.file));
                    if (b != null) {
                        try (FileOutputStream fos = new FileOutputStream(cache)) {
                            b.compress(Bitmap.CompressFormat.JPEG, 88, fos);
                        } catch (Exception ignored) {}
                        cache.setLastModified(Math.max(wp.mtime, 0));
                    }
                }
            }
            return b == null ? null : scaleDown(b, 640);
        } catch (Exception e) {
            return null;
        }
    }

    private Bitmap videoFrame(String url) {
        MediaMetadataRetriever r = new MediaMetadataRetriever();
        try {
            Map<String, String> headers = new HashMap<>();
            r.setDataSource(url, headers);
            Bitmap b = r.getFrameAtTime(-1);
            if (b == null) b = r.getFrameAtTime(0);
            return b;
        } catch (Exception e) {
            return null;
        } finally {
            try { r.release(); } catch (Exception ignored) {}
        }
    }

    private Bitmap downloadBitmap(String urlStr) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(urlStr).openConnection();
            c.setConnectTimeout(4000);
            c.setReadTimeout(8000);
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buf = new byte[32768];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                byte[] data = out.toByteArray();
                BitmapFactory.Options o = new BitmapFactory.Options();
                o.inJustDecodeBounds = true;
                BitmapFactory.decodeByteArray(data, 0, data.length, o);
                o.inSampleSize = sampleSize(o.outWidth, o.outHeight, 1400);
                o.inJustDecodeBounds = false;
                return BitmapFactory.decodeByteArray(data, 0, data.length, o);
            }
        } catch (Exception e) {
            return null;
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private int remoteAttempts = 0;

    private void loadRemoteWallpapers() {
        if (remoteLoaded || remoteAttempts >= 15) return;
        remoteAttempts++;
        pool.execute(() -> {
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(BASE + "/api/wallpapers").openConnection();
                c.setConnectTimeout(2000);
                c.setReadTimeout(4000);
                try (InputStream in = c.getInputStream()) {
                    ByteArrayOutputStream out = new ByteArrayOutputStream();
                    byte[] buf = new byte[8192];
                    int n;
                    while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    JSONArray arr = new JSONArray(out.toString("UTF-8"));
                    ArrayList<Wallpaper> extra = new ArrayList<>();
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject o = arr.getJSONObject(i);
                        String file = o.optString("name", "");
                        if (file.isEmpty()) continue;
                        Wallpaper w = new Wallpaper();
                        w.kind = o.optBoolean("live", false) ? 2 : 1;
                        w.file = file;
                        w.name = prettyName(file);
                        w.mtime = o.optLong("mtime", 0L) * 1000L;
                        extra.add(w);
                    }
                    ui.post(() -> {
                        wallpapers.addAll(extra);
                        remoteLoaded = true;
                        switchTab(activeTab);
                    });
                }
            } catch (Exception ignored) {
                ui.postDelayed(this::loadRemoteWallpapers, 4000);
            } finally {
                if (c != null) c.disconnect();
            }
        });
    }

    private String prettyName(String file) {
        String s = file;
        int dot = s.lastIndexOf('.');
        if (dot > 0) s = s.substring(0, dot);
        s = s.replace("-live", "").replace('_', ' ').replace('-', ' ').trim();
        StringBuilder sb = new StringBuilder();
        for (String part : s.split("\\s+")) {
            if (part.isEmpty()) continue;
            if (sb.length() > 0) sb.append(' ');
            sb.append(Character.toUpperCase(part.charAt(0))).append(part.substring(1));
        }
        return sb.length() == 0 ? file : sb.toString();
    }

    private View buildThemeCard() {
        LinearLayout card = makeCard();
        TextView h = cardTitle("Theme");
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hLp.bottomMargin = dp(16);
        card.addView(h, hLp);

        String cur = readText("dex_theme.txt", "");
        if (cur.isEmpty()) cur = "Theme_0";
        int accent = accentColor();

        String[][] themes = {{"Theme_0", "Theme 0"}, {"Theme_1", "Theme 1"}, {"Theme_2", "Theme 2"}};
        for (int i = 0; i < themes.length; i++) {
            String[] t = themes[i];
            boolean sel = t[0].equals(cur);

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(4), 0, dp(4), 0);

            View bullet = new View(this);
            GradientDrawable bulletBg = new GradientDrawable();
            bulletBg.setShape(GradientDrawable.OVAL);
            bulletBg.setColor(sel ? accent : Color.parseColor("#9CA3AF"));
            bullet.setBackground(bulletBg);
            LinearLayout.LayoutParams bulletLp = new LinearLayout.LayoutParams(dp(8), dp(8));
            bulletLp.rightMargin = dp(14);
            row.addView(bullet, bulletLp);

            TextView lbl = new TextView(this);
            lbl.setText(sel ? t[1] + " Selected" : t[1]);
            lbl.setTextColor(sel ? Color.parseColor("#555B66") : C_TEXT);
            lbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
            lbl.setIncludeFontPadding(false);
            lbl.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
            lbl.setLayoutParams(new LinearLayout.LayoutParams(
                    0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            row.addView(lbl);

            FrameLayout radio = new FrameLayout(this);
            GradientDrawable rBg = new GradientDrawable();
            rBg.setShape(GradientDrawable.OVAL);
            if (sel) {
                rBg.setColor(accent);
            } else {
                rBg.setColor(Color.TRANSPARENT);
                rBg.setStroke(dp(2), Color.parseColor("#9CA3AF"));
            }
            radio.setBackground(rBg);
            if (sel) {
                ImageView check = new ImageView(this);
                check.setImageResource(R.drawable.ic_check);
                check.setColorFilter(Color.WHITE);
                FrameLayout.LayoutParams clp = new FrameLayout.LayoutParams(dp(15), dp(15));
                clp.gravity = Gravity.CENTER;
                radio.addView(check, clp);
            }
            row.addView(radio, new LinearLayout.LayoutParams(dp(27), dp(27)));

            row.setOnClickListener(v -> {
                writeText("dex_theme.txt", t[0]);
                switchTab(2);
                Toast.makeText(this, t[1] + " selected", Toast.LENGTH_SHORT).show();
            });
            LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, dp(62));
            if (i < 2) rowLp.bottomMargin = dp(10);
            card.addView(row, rowLp);
        }
        return card;
    }

    private View buildSettingsCard() {
        LinearLayout card = makeCard();
        TextView h = cardTitle("Settings");
        LinearLayout.LayoutParams hLp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hLp.bottomMargin = dp(10);
        card.addView(h, hLp);

        String accentName = ACCENT_NAMES[accentIndex()];
        boolean notif = DexStatus.notificationsEnabled(this);

        addSettingRow(card, "Accent Color", accentName, v -> {
            int next = (accentIndex() + 1) % ACCENTS.length;
            writeText("dex_accent.txt", ACCENTS[next]);
            switchTab(3);
        }, true);
        addSettingRow(card, "Bridge Connection", "ON", null, true);
        addSettingRow(card, "Notification Access", notif ? "Granted" : "Allow", v -> {
            try {
                startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
            } catch (Exception e) {
                Toast.makeText(this, "Notification access settings unavailable", Toast.LENGTH_SHORT).show();
            }
        }, true);
        addSettingRow(card, "About DeX One", "v" + versionName(), v -> {
            Toast.makeText(this, "Checking for updates\u2026", Toast.LENGTH_SHORT).show();
            UpdateManager.checkAndInstall(this, false);
        }, false);
        return card;
    }

    private void addSettingRow(LinearLayout parent, String key, String value,
                               View.OnClickListener onClick, boolean divider) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(2), 0, dp(2), 0);
        row.setLayoutParams(new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(63)));

        TextView tk = new TextView(this);
        tk.setText(key);
        tk.setTextColor(C_TEXT);
        tk.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        tk.setIncludeFontPadding(false);
        tk.setLayoutParams(new LinearLayout.LayoutParams(
                0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView tv = new TextView(this);
        tv.setText(value);
        tv.setTextColor(C_MUTED);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        tv.setIncludeFontPadding(false);

        row.addView(tk);
        row.addView(tv);
        if (onClick != null) row.setOnClickListener(onClick);
        parent.addView(row);

        if (divider) {
            View line = new View(this);
            line.setBackgroundColor(Color.parseColor("#E9EBEF"));
            LinearLayout.LayoutParams lineLp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, dp(1));
            parent.addView(line, lineLp);
        }
    }

    private Bitmap loadCurrentWallpaper() {
        String mode = readText("dex_wp_mode.txt", "live");
        if ("live".equals(mode)) {
            String live = readText("dex_live.txt", "");
            if (!live.isEmpty()) {
                File cache = new File(getCacheDir(), "dexwp_" + safeName(live) + ".jpg");
                if (cache.exists()) {
                    Bitmap b = decodeFile(cache, 1100);
                    if (b != null) return b;
                }
            }
        }
        File wp = new File(getFilesDir(), "dex_wallpaper.jpg");
        if (wp.exists() && wp.length() > 100) {
            Bitmap b = decodeFile(wp, 1100);
            if (b != null) return b;
        }
        return decodeResource(R.drawable.home_hero, 960);
    }

    private void bindLivePreview(final ImageView preview) {
        String live = readText("dex_live.txt", "");
        if (!live.isEmpty()) {
            File cache = new File(getCacheDir(), "dexwp_" + safeName(live) + ".jpg");
            if (cache.exists()) return;
        }
        if ("live".equals(readText("dex_wp_mode.txt", "live")) && !live.isEmpty()) {
            final String name = live;
            pool.execute(() -> {
                Bitmap b = videoFrame(BASE + "/wallpapers/" + Uri.encode(name));
                if (b != null) {
                    ui.post(() -> preview.setImageBitmap(b));
                }
            });
        }
    }

    private Bitmap decodeResource(int resId, int target) {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeResource(getResources(), resId, o);
        o.inSampleSize = sampleSize(o.outWidth, o.outHeight, target);
        o.inJustDecodeBounds = false;
        return BitmapFactory.decodeResource(getResources(), resId, o);
    }

    private Bitmap decodeFile(File f, int target) {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(f.getAbsolutePath(), o);
        o.inSampleSize = sampleSize(o.outWidth, o.outHeight, target);
        o.inJustDecodeBounds = false;
        return BitmapFactory.decodeFile(f.getAbsolutePath(), o);
    }

    private int sampleSize(int w, int h, int target) {
        int s = 1;
        while (w / s > target * 2 || h / s > target * 2) s *= 2;
        return s;
    }

    private Bitmap scaleDown(Bitmap b, int max) {
        int w = b.getWidth();
        int h = b.getHeight();
        int big = Math.max(w, h);
        if (big <= max) return b;
        float scale = (float) max / big;
        return Bitmap.createScaledBitmap(b,
                Math.max(1, Math.round(w * scale)),
                Math.max(1, Math.round(h * scale)), true);
    }

    private String safeName(String name) {
        return name.replaceAll("[^A-Za-z0-9._-]", "_");
    }

    private int accentIndex() {
        String v = readText("dex_accent.txt", "");
        for (int i = 0; i < ACCENTS.length; i++) {
            if (ACCENTS[i].equalsIgnoreCase(v)) return i;
        }
        return 0;
    }

    private int accentColor() {
        return Color.parseColor(ACCENTS[accentIndex()]);
    }

    private String versionName() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return pi.versionName == null ? "1.0" : pi.versionName;
        } catch (Exception e) {
            return "1.0";
        }
    }

    private GradientDrawable roundBg(int color, int radiusDp, int strokeDp, int strokeColor) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(dp(strokeDp), strokeColor);
        return g;
    }

    private ViewOutlineProvider roundOutline(final int radiusDp) {
        return new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, android.graphics.Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), dp(radiusDp));
                outline.setAlpha(1f);
            }
        };
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private int dp(float v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private String readText(String name, String fallback) {
        File f = new File(getFilesDir(), name);
        if (!f.exists()) return fallback;
        try (java.io.BufferedReader br = new java.io.BufferedReader(new java.io.FileReader(f))) {
            String l = br.readLine();
            return l == null || l.trim().isEmpty() ? fallback : l.trim();
        } catch (Exception e) {
            return fallback;
        }
    }

    private void writeText(String name, String value) {
        try (FileOutputStream fos = new FileOutputStream(new File(getFilesDir(), name))) {
            fos.write(value.getBytes());
        } catch (Exception ignored) {}
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_PICK_WALLPAPER && resultCode == RESULT_OK
                && data != null && data.getData() != null) {
            Uri uri = data.getData();
            try (InputStream in = getContentResolver().openInputStream(uri);
                 FileOutputStream out = new FileOutputStream(
                         new File(getFilesDir(), "dex_wallpaper.jpg"))) {
                byte[] buf = new byte[8192];
                int n;
                while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                writeText("dex_wp_mode.txt", "static");
                Toast.makeText(this, "Wallpaper updated", Toast.LENGTH_SHORT).show();
                switchTab(0);
            } catch (Exception e) {
                Toast.makeText(this, "Failed: " + e.getMessage(), Toast.LENGTH_SHORT).show();
            }
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        // Notification access is granted in system settings, so refresh the card
        // when the user comes back from that screen.
        if (activeTab == 3 && contentHost != null) switchTab(3);
    }

    @Override
    protected void onDestroy() {
        pool.shutdownNow();
        super.onDestroy();
    }

    static class SquareImageView extends ImageView {
        SquareImageView(Activity c) {
            super(c);
        }

        @Override
        protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
            super.onMeasure(widthMeasureSpec, widthMeasureSpec);
            int w = getMeasuredWidth();
            setMeasuredDimension(w, w);
        }
    }
}
