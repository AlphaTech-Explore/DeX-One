package com.alphatech.dexcompanion;

import android.service.notification.NotificationListenerService;
import android.service.notification.StatusBarNotification;

/** Mirrors posted notifications into the snapshot served to DeX One. */
public class DexNotificationListener extends NotificationListenerService {
    @Override
    public void onListenerConnected() {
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
}
