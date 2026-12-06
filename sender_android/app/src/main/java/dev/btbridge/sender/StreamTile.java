package dev.btbridge.sender;

import android.app.PendingIntent;
import android.content.Intent;
import android.graphics.drawable.Icon;
import android.os.Build;
import android.service.quicksettings.Tile;
import android.service.quicksettings.TileService;

/** One-tap switch in the Quick Settings shade: start / stop streaming the phone's audio to the Mac. */
public class StreamTile extends TileService {

    @Override
    public void onStartListening() { refresh(); }

    @SuppressWarnings("deprecation")
    @Override
    public void onClick() {
        if (StreamService.running) {
            stopService(new Intent(this, StreamService.class));
            refresh();
            return;
        }
        // Android requires the user to confirm audio capture each time, so the tile opens the app,
        // which starts streaming with your last-used mode as soon as it has found the Mac.
        Intent i = new Intent(this, MainActivity.class)
                .putExtra("autostart", true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 0, i,
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        } else {
            startActivityAndCollapse(i);
        }
    }

    private void refresh() {
        Tile t = getQsTile();
        if (t == null) return;
        t.setLabel("btBRIDGE");
        t.setIcon(Icon.createWithResource(this, R.drawable.ic_headphones));
        t.setState(StreamService.running ? Tile.STATE_ACTIVE : Tile.STATE_INACTIVE);
        t.updateTile();
    }
}
