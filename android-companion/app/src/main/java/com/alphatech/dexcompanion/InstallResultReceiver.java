package com.alphatech.dexcompanion;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.widget.Toast;

public class InstallResultReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -1);
        if (status == PackageInstaller.STATUS_SUCCESS) {
            Toast.makeText(context, "DeX One updated", Toast.LENGTH_SHORT).show();
        } else {
            String msg = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
            if (msg != null && !msg.isEmpty()) {
                Toast.makeText(context, "Update: " + msg, Toast.LENGTH_LONG).show();
            }
        }
    }
}
