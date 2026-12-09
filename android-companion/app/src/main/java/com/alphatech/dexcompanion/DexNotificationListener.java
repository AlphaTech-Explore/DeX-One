package com.alphatech.dexcompanion;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/** Mirrors posted notifications into the snapshot served to DeX One. */
public class DexNotificationListener extends NotificationListenerService {
    private static DexNotificationListener instance;

    /** Cancel notifications on the phone (requested from DeX One on the PC). */
    static synchronized boolean dismissKeys(String[] keys) {
        DexNotificationListener self = instance;
        if (self == null) return false;
        try {
            if (keys == null) {
                self.cancelAllNotifications();
                return true;
            }
            for (String key : keys) {
                if (key == null || key.isEmpty()) continue;
                try {
                    self.cancelNotification(key);
                } catch (Exception ignored) {}
            }
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    @Override
    public void onListenerConnected() {
        instance = this;
        try {
            StatusBarNotification[] active = getActiveNotifications();
            if (active == null) return;
            for (int i = active.length - 1; i >= 0; i--) {
                DexNotificationStore.capture(this, active[i]);
            }
        } catch (Exception ignored) {}
    }

    @Override
    public void onNotificationPosted(StatusBarNotification sbn) {
        DexNotificationStore.capture(this, sbn);
    }

    @Override
    public void onNotificationRemoved(StatusBarNotification sbn) {
        if (sbn != null) DexNotificationStore.remove(this, sbn.getKey());
    }

    /** Post a DeX One update-available notification on the phone itself. */
    static synchronized boolean postUpdateNotification(String title, String text, String url) {
        DexNotificationListener self = instance;
        if (self == null) return false;
        try {
            NotificationManager nm = (NotificationManager) self.getSystemService(NOTIFICATION_SERVICE);
            if (nm == null) return false;
            String channelId = "dexone_updates";
            if (Build.VERSION.SDK_INT >= 26) {
                NotificationChannel ch = new NotificationChannel(channelId, "DeX One updates", NotificationManager.IMPORTANCE_DEFAULT);
                ch.setDescription("DeX One update notifications");
                nm.createNotificationChannel(ch);
            }
            String safeUrl = (url != null && !url.isEmpty())
                    ? url : "https://github.com/AlphaTech-Explore/DeX-One/releases/latest";
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(safeUrl));
            PendingIntent pi = PendingIntent.getActivity(self, 0, intent,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            String safeTitle = (title != null && !title.isEmpty()) ? title : "DeX One update available";
            String safeText = text != null ? text : "Open DeX One on your PC to update.";
            Notification n = new Notification.Builder(self, channelId)
                    .setSmallIcon(android.R.drawable.stat_sys_download_done)
                    .setContentTitle(safeTitle)
                    .setContentText(safeText)
                    .setStyle(new Notification.BigTextStyle().bigText(safeText))
                    .setContentIntent(pi)
                    .setAutoCancel(true)
                    .build();
            nm.notify(4401, n);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    @Override
    public void onListenerDisconnected() {
        if (instance == this) instance = null;
        super.onListenerDisconnected();
    }
}
