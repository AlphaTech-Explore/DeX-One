package com.alphatech.dexcompanion;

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

    @Override
    public void onListenerDisconnected() {
        if (instance == this) instance = null;
        super.onListenerDisconnected();
    }
}
