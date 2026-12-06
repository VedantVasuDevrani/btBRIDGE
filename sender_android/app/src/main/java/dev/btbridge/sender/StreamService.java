package dev.btbridge.sender;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.IntentFilter;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioPlaybackCaptureConfiguration;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.VolumeProvider;
import android.media.projection.MediaProjection;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.media.projection.MediaProjectionManager;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.util.Log;
import android.widget.Toast;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/**
 * Foreground service that captures audio and streams it to the btBRIDGE receiver over UDP.
 *
 * Modes:  "mic"    microphone only
 *         "mix"    microphone + audio played by other apps (summed)
 *         "system" audio played by other apps only
 *
 * Packet format (same as btbridge/protocol.py): version(1) channels(1) rate/100 (u16 LE) seq (u32 LE) + PCM16 LE.
 */
public class StreamService extends Service {
    public static final String ACTION_STOP = "dev.btbridge.sender.STOP";
    public static volatile boolean running = false;
    public static volatile String lastMode = "";
    /** True while the phone is playing something Android will not let us capture (Spotify, Chrome...). */
    public static volatile boolean blocked = false;

    private static final String TAG = "btBRIDGE";
    private static final String CHANNEL = "btbridge_stream";
    private static final int NOTIF_ID = 1;
    private static final int RATE = 48000;
    private static final int FRAME = RATE / 100;          // 10 ms

    private volatile boolean stop = false;
    private volatile String host;
    private volatile int port;
    private boolean muteLocal = true;
    private PairingCrypto.Sealer audioSealer, ctlSealer;      // public Wi-Fi mode: one per thread
    private AudioManager am;
    private int savedVolume = -1;                 // volume to give back while capture is blocked
    private int originalVolume = -1;              // volume before btBRIDGE touched it
    private volatile boolean silenced = false;
    private volatile long lastSysAudio = 0;
    private MediaSession session;
    private BroadcastReceiver volumeGuard;
    private final ExecutorService ctl = Executors.newSingleThreadExecutor();
    private DatagramSocket ctlSock;                  // only touched from the ctl executor thread
    private int ctlId = 0;
    private Thread worker;
    private MediaProjection projection;
    private AudioRecord mic, sys;
    private PowerManager.WakeLock wakeLock;
    private WifiManager.WifiLock wifiLock;
    private final LinkedBlockingQueue<short[]> micQ = new LinkedBlockingQueue<>(8);
    private final LinkedBlockingQueue<short[]> sysQ = new LinkedBlockingQueue<>(8);

    @Override public IBinder onBind(Intent intent) { return null; }

    @SuppressWarnings("deprecation")
    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null || ACTION_STOP.equals(intent.getAction())) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (running) return START_NOT_STICKY;

        final String host = intent.getStringExtra("host");
        final int port = intent.getIntExtra("port", 50004);
        this.host = host;
        this.port = port;
        muteLocal = intent.getBooleanExtra("muteLocal", true);
        final byte[] pairKey = intent.getByteArrayExtra("key");   // null = home Wi-Fi, plain packets
        final String mode = intent.getStringExtra("mode") == null ? "mic" : intent.getStringExtra("mode");
        final int resultCode = intent.getIntExtra("resultCode", 0);
        final Intent projData = intent.getParcelableExtra("projection");
        final boolean needProj = !"mic".equals(mode);
        final boolean needMic = !"system".equals(mode);

        // The foreground service (with the right types) must be running BEFORE we touch MediaProjection.
        Notification n = buildNotification(host, mode);
        if (Build.VERSION.SDK_INT >= 29) {
            int type = 0;
            if (needMic && Build.VERSION.SDK_INT >= 30) type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE;
            if (needProj) type |= ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION;
            startForeground(NOTIF_ID, n, type);
        } else {
            startForeground(NOTIF_ID, n);
        }

        try {
            if (pairKey != null) {
                audioSealer = new PairingCrypto.Sealer(pairKey);
                ctlSealer = new PairingCrypto.Sealer(pairKey);
            }
            if (needProj) {
                if (Build.VERSION.SDK_INT < 29 || projData == null) throw new IllegalStateException("App audio needs Android 10+");
                MediaProjectionManager mpm = getSystemService(MediaProjectionManager.class);
                projection = mpm.getMediaProjection(resultCode, projData);
                projection.registerCallback(new MediaProjection.Callback() {   // required on Android 14+
                    @Override public void onStop() { stopSelf(); }
                }, new Handler(Looper.getMainLooper()));
                sys = buildSystemRecord();
            }
            if (needMic) {
                mic = buildMicRecord();
                if (mic == null) throw new IllegalStateException("Microphone unavailable");
            }
        } catch (Exception e) {
            Log.e(TAG, "setup failed", e);
            toast("btBRIDGE: " + e.getMessage());
            stopSelf();
            return START_NOT_STICKY;
        }

        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "btbridge:stream");
        wakeLock.acquire();
        WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        // Stops Wi-Fi power-save from adding tens of milliseconds of latency.
        wifiLock = wm.createWifiLock(Build.VERSION.SDK_INT >= 29 ? WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                : WifiManager.WIFI_MODE_FULL_HIGH_PERF, "btbridge:wifi");
        wifiLock.acquire();

        blocked = false;
        running = true;
        lastMode = mode;
        setupVolumeControl(needProj);
        if (mic != null) startReader(mic, false, micQ, "mic-reader");
        if (sys != null) startReader(sys, true, sysQ, "sys-reader");
        worker = new Thread(() -> sendLoop(host, port, mode), "btbridge-send");
        worker.start();
        return START_NOT_STICKY;
    }

    // ------------------------------------------------------------------ capture
    private AudioRecord buildMicRecord() {
        int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        int size = Math.max(min, FRAME * 2 * 2);          // small buffer = low capture latency
        for (int source : new int[]{MediaRecorder.AudioSource.UNPROCESSED, MediaRecorder.AudioSource.MIC}) {
            try {
                AudioRecord r = new AudioRecord(source, RATE, AudioFormat.CHANNEL_IN_MONO,
                        AudioFormat.ENCODING_PCM_16BIT, size);
                if (r.getState() == AudioRecord.STATE_INITIALIZED) return r;
                r.release();
            } catch (Exception ignored) { }
        }
        return null;
    }

    @android.annotation.TargetApi(29)
    private AudioRecord buildSystemRecord() {
        AudioPlaybackCaptureConfiguration cfg = new AudioPlaybackCaptureConfiguration.Builder(projection)
                .addMatchingUsage(AudioAttributes.USAGE_MEDIA)
                .addMatchingUsage(AudioAttributes.USAGE_GAME)
                .addMatchingUsage(AudioAttributes.USAGE_UNKNOWN)
                .build();
        AudioFormat fmt = new AudioFormat.Builder()
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setSampleRate(RATE)
                .setChannelMask(AudioFormat.CHANNEL_IN_STEREO)
                .build();
        return new AudioRecord.Builder()
                .setAudioFormat(fmt)
                .setAudioPlaybackCaptureConfig(cfg)
                .setBufferSizeInBytes(FRAME * 4 * 4)
                .build();
    }

    /** Reads 10 ms frames (stereo is mixed down to mono) into a small queue, dropping the oldest when full. */
    private void startReader(final AudioRecord rec, final boolean stereo, final LinkedBlockingQueue<short[]> q, String name) {
        new Thread(() -> {
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
            short[] buf = new short[stereo ? FRAME * 2 : FRAME];
            try {
                rec.startRecording();
                while (!stop) {
                    int got = 0;
                    while (got < buf.length && !stop) {
                        int n = rec.read(buf, got, buf.length - got);
                        if (n <= 0) throw new IllegalStateException("AudioRecord.read returned " + n);
                        got += n;
                    }
                    if (stop) break;
                    if (stereo) {                                         // is anything actually being captured?
                        int peak = 0;
                        for (short v : buf) { int a = v < 0 ? -v : v; if (a > peak) peak = a; }
                        if (peak > 8) lastSysAudio = SystemClock.uptimeMillis();
                    }
                    short[] f = new short[FRAME];
                    if (stereo) {
                        for (int i = 0; i < FRAME; i++) f[i] = (short) ((buf[2 * i] + buf[2 * i + 1]) / 2);
                    } else {
                        System.arraycopy(buf, 0, f, 0, FRAME);
                    }
                    while (!q.offer(f)) q.poll();
                }
            } catch (Exception e) {
                if (!stop) { Log.e(TAG, name + " failed", e); stopSelf(); }
            }
        }, name).start();
    }

    // ------------------------------------------------------------------ network
    private void sendLoop(String host, int port, String mode) {
        android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_URGENT_AUDIO);
        DatagramSocket sock = null;
        try {
            InetAddress addr = InetAddress.getByName(host);
            sock = new DatagramSocket();
            try { sock.setTrafficClass(0xB8); } catch (Exception ignored) { }     // DSCP EF: Wi-Fi voice queue
            ByteBuffer bb = ByteBuffer.allocate(8 + FRAME * 2).order(ByteOrder.LITTLE_ENDIAN);
            int seq = 0;
            while (!stop) {
                short[] out;
                if ("mic".equals(mode)) {
                    trim(micQ, 3);
                    out = micQ.poll(100, TimeUnit.MILLISECONDS);
                } else if ("system".equals(mode)) {
                    trim(sysQ, 3);
                    out = sysQ.poll(100, TimeUnit.MILLISECONDS);
                } else {                                                  // mix: paced by the microphone
                    trim(micQ, 3);
                    trim(sysQ, 2);
                    short[] m = micQ.poll(100, TimeUnit.MILLISECONDS);
                    short[] s = sysQ.poll();
                    out = m == null ? null : mix(m, s);
                }
                if (out == null) continue;
                bb.clear();
                bb.put((byte) 1).put((byte) 1).putShort((short) (RATE / 100)).putInt(seq++);
                for (short v : out) bb.putShort(v);
                try {
                    byte[] payload = bb.array();
                    int len = bb.position();
                    if (audioSealer != null) {
                        payload = audioSealer.seal(payload, len);
                        len = payload.length;
                    }
                    sock.send(new DatagramPacket(payload, len, addr, port));
                } catch (java.io.IOException e) {                         // Wi-Fi hiccup: keep going
                    Thread.sleep(20);
                }
            }
        } catch (InterruptedException ignored) {
        } catch (Exception e) {
            Log.e(TAG, "send loop failed", e);
            toast("btBRIDGE: " + e.getMessage());
            stopSelf();
        } finally {
            if (sock != null) sock.close();
        }
    }

    private static void trim(LinkedBlockingQueue<short[]> q, int keep) {
        while (q.size() > keep) q.poll();                                 // never let stale audio pile up
    }

    private static short[] mix(short[] a, short[] b) {
        if (b == null) return a;
        short[] o = new short[a.length];
        for (int i = 0; i < a.length; i++) {
            int v = a[i] + b[i];
            o[i] = (short) Math.max(-32768, Math.min(32767, v));
        }
        return o;
    }

    // ------------------------------------------------------- volume + silence
    /**
     * Phone volume keys drive the MAC's volume, and (optionally) the phone itself is silenced.
     *
     * - A remote-playback MediaSession receives the hardware volume keys instead of Android's own volume,
     *   including with the screen off.
     * - Phone-audio capture is taken before the speaker volume (as far as Android's loopback goes), so the
     *   phone's media volume can sit at 0 while the Mac still gets full-level audio.
     * - If a volume change still slips through, a guard resets the phone to 0 and counts it as "volume up".
     */
    @SuppressWarnings("deprecation")
    private void setupVolumeControl(boolean silencePhone) {
        if (!muteLocal) return;
        am = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        try {
            session = new MediaSession(this, "btBRIDGE");
            session.setPlaybackState(new PlaybackState.Builder()
                    .setActions(0).setState(PlaybackState.STATE_PLAYING, 0, 1f).build());
            session.setPlaybackToRemote(new VolumeProvider(VolumeProvider.VOLUME_CONTROL_RELATIVE, 100, 50) {
                @Override
                public void onAdjustVolume(int direction) {
                    if (direction == AudioManager.ADJUST_TOGGLE_MUTE) sendControl(2, 0);
                    else if (direction > 0) sendControl(1, 1);
                    else if (direction < 0) sendControl(1, -1);
                }
            });
            session.setActive(true);
        } catch (Exception e) {
            Log.w(TAG, "volume session failed", e);
        }
        if (!silencePhone) return;
        try {
            originalVolume = savedVolume = am.getStreamVolume(AudioManager.STREAM_MUSIC);
            am.setStreamVolume(AudioManager.STREAM_MUSIC, 0, 0);
            silenced = true;
        } catch (Exception e) {
            Log.w(TAG, "could not silence phone", e);
            originalVolume = savedVolume = -1;
            return;
        }
        volumeGuard = new BroadcastReceiver() {
            @Override
            public void onReceive(Context c, Intent i) {
                int type = i.getIntExtra("android.media.EXTRA_VOLUME_STREAM_TYPE", -1);
                int value = i.getIntExtra("android.media.EXTRA_VOLUME_STREAM_VALUE", 0);
                if (type == AudioManager.STREAM_MUSIC && value > 0 && running && silenced) {
                    try { am.setStreamVolume(AudioManager.STREAM_MUSIC, 0, 0); } catch (Exception ignored) { }
                    sendControl(1, 1);
                }
            }
        };
        IntentFilter f = new IntentFilter("android.media.VOLUME_CHANGED_ACTION");
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(volumeGuard, f, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(volumeGuard, f);
        startBlockMonitor();
    }

    /** Silence or un-silence the phone; un-silencing also hands the volume keys back to Android. */
    private synchronized void setSilenced(boolean on) {
        if (am == null || silenced == on) return;
        try {
            if (on) {
                int now = am.getStreamVolume(AudioManager.STREAM_MUSIC);
                if (now > 0) savedVolume = now;
                am.setStreamVolume(AudioManager.STREAM_MUSIC, 0, 0);
                if (session != null) session.setActive(true);
                silenced = true;
            } else {
                silenced = false;                                         // before the volume change, so the guard ignores it
                int back = savedVolume > 0 ? savedVolume : am.getStreamMaxVolume(AudioManager.STREAM_MUSIC) / 2;
                am.setStreamVolume(AudioManager.STREAM_MUSIC, back, 0);
                if (session != null) session.setActive(false);
            }
        } catch (Exception e) {
            Log.w(TAG, "silence toggle failed", e);
        }
    }

    /**
     * Some apps (Spotify, Chrome) forbid audio capture. If music is playing but nothing has been captured for
     * a few seconds, give the phone its sound back and tell the UI; once capturable audio appears, silence again.
     */
    private void startBlockMonitor() {
        lastSysAudio = SystemClock.uptimeMillis();
        new Thread(() -> {
            while (!stop) {
                try { Thread.sleep(250); } catch (InterruptedException e) { return; }
                long now = SystemClock.uptimeMillis();
                boolean hearing = now - lastSysAudio < 1500;
                boolean playing = am.isMusicActive();
                if (silenced && playing && now - lastSysAudio > 4000) {
                    setSilenced(false);
                    blocked = true;
                } else if (!silenced && hearing) {
                    setSilenced(true);
                    blocked = false;
                }
                if (!playing) blocked = false;
            }
        }, "btbridge-block-monitor").start();
    }

    /** Control packet: {2, command, value, id} - sent twice; the Mac drops the duplicate. */
    private void sendControl(final int cmd, final int value) {
        final byte id = (byte) (ctlId++);
        final String h = host;
        final int p = port;
        ctl.execute(() -> {
            try {
                if (ctlSock == null) ctlSock = new DatagramSocket();
                byte[] b = {2, (byte) cmd, (byte) value, id};
                if (ctlSealer != null) b = ctlSealer.seal(b, b.length);
                InetAddress a = InetAddress.getByName(h);
                for (int i = 0; i < 2; i++) {
                    ctlSock.send(new DatagramPacket(b, b.length, a, p));
                    Thread.sleep(4);
                }
            } catch (Exception ignored) { }
        });
    }

    // ------------------------------------------------------------ notification
    private Notification buildNotification(String host, String mode) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        nm.createNotificationChannel(new NotificationChannel(CHANNEL, "btBRIDGE streaming", NotificationManager.IMPORTANCE_LOW));
        PendingIntent stopPi = PendingIntent.getService(this, 0,
                new Intent(this, StreamService.class).setAction(ACTION_STOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent openPi = PendingIntent.getActivity(this, 0, new Intent(this, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE);
        String what = "mic".equals(mode) ? "microphone" : "mix".equals(mode) ? "microphone + app audio" : "app audio";
        return new Notification.Builder(this, CHANNEL)
                .setContentTitle("btBRIDGE is streaming")
                .setContentText("Sending " + what + " to " + host)
                .setSmallIcon(R.drawable.ic_headphones)
                .setContentIntent(openPi)
                .setOngoing(true)
                .addAction(android.R.drawable.ic_menu_close_clear_cancel, "Stop", stopPi)
                .build();
    }

    private void toast(String msg) {
        new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(getApplicationContext(), msg, Toast.LENGTH_LONG).show());
    }

    // ----------------------------------------------------------------- cleanup
    @Override
    public void onDestroy() {
        stop = true;
        running = false;
        if (worker != null) worker.interrupt();
        for (AudioRecord r : new AudioRecord[]{mic, sys}) {
            if (r != null) {
                try { r.stop(); } catch (Exception ignored) { }
                r.release();
            }
        }
        if (projection != null) projection.stop();
        if (volumeGuard != null) {
            try { unregisterReceiver(volumeGuard); } catch (Exception ignored) { }
        }
        if (session != null) {
            session.setActive(false);
            session.release();
        }
        if (am != null && originalVolume >= 0) {
            try { am.setStreamVolume(AudioManager.STREAM_MUSIC, originalVolume, 0); } catch (Exception ignored) { }
        }
        blocked = false;
        ctl.execute(() -> { if (ctlSock != null) ctlSock.close(); });
        ctl.shutdown();
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        if (wifiLock != null && wifiLock.isHeld()) wifiLock.release();
        super.onDestroy();
    }
}
