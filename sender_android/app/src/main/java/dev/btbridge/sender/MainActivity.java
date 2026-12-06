package dev.btbridge.sender;

import android.Manifest;
import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.media.projection.MediaProjectionManager;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputFilter;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;

/** btBRIDGE sender: pick what to send, tap the orb. The Mac is found automatically over Bonjour (NSD). */
public class MainActivity extends Activity {
    private static final int REQ_PERMS = 1, REQ_PROJECTION = 2;
    private static final String SERVICE_TYPE = "_btbridge._tcp.";
    private static final int MATCH = ViewGroup.LayoutParams.MATCH_PARENT, WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private SharedPreferences prefs;

    private AuroraBackground aurora;
    private TextView pillText, status, notice, hostLabel;
    private View pillDot, halo, orb;
    private ImageView orbIcon;
    private EditText hostField;
    private Switch silenceSwitch;
    private final View[] cards = new View[4];
    private final ImageView[] checks = new ImageView[4];
    private LinearLayout modeBox, guide;
    private ObjectAnimator pulse;
    private int selected = 1;
    private boolean lastOn = false;
    private long statusHoldUntil = 0;

    private NsdManager nsd;
    private NsdManager.DiscoveryListener discovery;
    private final CopyOnWriteArrayList<String> candidates = new CopyOnWriteArrayList<>();
    private volatile boolean reachable = false;       // the Mac answered our hello: a real round trip
    private volatile String reachableHost;
    private volatile int failStreak = 0;
    private volatile String typedHost = "";
    // Public Wi-Fi mode (pairing code)
    private Switch publicSwitch;
    private EditText codeField;
    private LinearLayout codeRow;
    private volatile boolean publicMode = false;
    private volatile String pairCode = "";
    private volatile byte[] pairSalt, pairKey;
    private volatile String keyFor = "";
    private volatile int pairState = 0;          // 0 open, 1 Mac wants a code, 2 wrong code, 3 paired + encrypted
    private Thread presence;
    private volatile boolean presenceRun = false;
    private volatile String foundHost, foundName;
    private volatile int foundPort = 50004;
    private boolean resolving = false;

    private String pendingMode = "system", targetHost;
    private int targetPort = 50004;
    private long autostartDeadline;

    // ------------------------------------------------------------------ layout
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(0xFF0C0B0A);
        getWindow().setNavigationBarColor(0xFF0C0B0A);
        prefs = getSharedPreferences("btbridge", MODE_PRIVATE);
        selected = prefs.getInt("mode", 1);
        if (selected < 1 || selected > 3) selected = 1;

        FrameLayout root = new FrameLayout(this);
        aurora = new AuroraBackground(this);
        root.addView(aurora, new FrameLayout.LayoutParams(MATCH, MATCH));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setOverScrollMode(View.OVER_SCROLL_NEVER);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(20), dp(22), dp(20), dp(28));
        scroll.addView(col, new ScrollView.LayoutParams(MATCH, WRAP));
        root.addView(scroll, new FrameLayout.LayoutParams(MATCH, MATCH));

        buildHeader(col);
        buildOrb(col);
        buildGuide(col);
        buildModes(col);
        buildOptions(col);
        setContentView(root);

        applyStreamingUi(StreamService.running);
        selectMode(selected);
        startDiscovery();
        startPresence();
        tick.run();
        maybeAutostart(getIntent());
    }

    private void buildHeader(LinearLayout col) {
        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);

        LinearLayout titles = new LinearLayout(this);
        titles.setOrientation(LinearLayout.VERTICAL);
        TextView mark = text("btBRIDGE", 30, Glass.ACCENT_HI, false);
        mark.setTypeface(Typeface.create("serif", Typeface.BOLD));
        titles.addView(mark);
        TextView tag = text("PHONE AUDIO · LAPTOP EARPHONES", 10.5f, Glass.MUTED, false);
        tag.setLetterSpacing(0.18f);
        tag.setPadding(0, dp(3), 0, 0);
        titles.addView(tag);
        header.addView(titles, new LinearLayout.LayoutParams(0, WRAP, 1f));

        LinearLayout pill = new LinearLayout(this);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setPadding(dp(12), dp(7), dp(14), dp(7));
        pill.setBackground(Glass.panel(this, 20, false));
        pillDot = new View(this);
        LinearLayout.LayoutParams dot = new LinearLayout.LayoutParams(dp(8), dp(8));
        dot.rightMargin = dp(8);
        pill.addView(pillDot, dot);
        pillText = text("Searching", 13, Glass.TEXT, false);
        pill.addView(pillText);
        header.addView(pill);
        col.addView(header);

        View rule = new View(this);                              // brass hairline under the header
        rule.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                new int[]{0x00C8A04A, 0xCCC8A04A, 0x00C8A04A}));
        LinearLayout.LayoutParams rl = new LinearLayout.LayoutParams(MATCH, Math.max(1, dp(1)));
        rl.topMargin = dp(14);
        col.addView(rule, rl);
    }

    private void buildOrb(LinearLayout col) {
        FrameLayout wrap = new FrameLayout(this);
        halo = new View(this);
        halo.setBackground(Glass.oval(0x66C8A04A));
        halo.setAlpha(0f);
        orb = new View(this);
        orb.setBackground(Glass.orb(this, false));
        orbIcon = new ImageView(this);
        orbIcon.setImageResource(R.drawable.ic_play);
        orbIcon.setColorFilter(Glass.TEXT);
        wrap.addView(halo, new FrameLayout.LayoutParams(dp(190), dp(190), Gravity.CENTER));
        wrap.addView(orb, new FrameLayout.LayoutParams(dp(168), dp(168), Gravity.CENTER));
        wrap.addView(orbIcon, new FrameLayout.LayoutParams(dp(60), dp(60), Gravity.CENTER));
        wrap.setContentDescription("Start or stop streaming");
        wrap.setOnClickListener(v -> onButton());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(240), dp(240));
        lp.gravity = Gravity.CENTER_HORIZONTAL;
        lp.topMargin = dp(14);
        col.addView(wrap, lp);

        status = text("Looking for your Mac…", 16, Glass.TEXT, false);
        status.setGravity(Gravity.CENTER);
        col.addView(status, new LinearLayout.LayoutParams(MATCH, WRAP));

        notice = text("", 13.5f, Glass.AMBER, false);
        notice.setGravity(Gravity.CENTER);
        notice.setPadding(dp(8), dp(8), dp(8), 0);
        notice.setVisibility(View.GONE);
        col.addView(notice, new LinearLayout.LayoutParams(MATCH, WRAP));
    }

    /** Three-step guide, shown until the first successful start. */
    private void buildGuide(LinearLayout col) {
        if (prefs.getBoolean("onboarded", false)) return;
        LinearLayout card = glassRow(18);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.START);
        TextView head = text("GETTING STARTED", 11, Glass.ACCENT, true);
        head.setLetterSpacing(0.2f);
        card.addView(head);
        String[] steps = {"1   Open btBRIDGE on your Mac",
                          "2   Wait for the green Connected light above",
                          "3   Pick what to send, then tap the button"};
        for (String step : steps) {
            TextView t = text(step, 14, Glass.TEXT, false);
            t.setPadding(0, dp(7), 0, 0);
            card.addView(t);
        }
        LinearLayout.LayoutParams lp = rowParams();
        lp.topMargin = dp(8);
        col.addView(card, lp);
        guide = card;
    }

    private void buildModes(LinearLayout col) {
        col.addView(sectionLabel("WHAT TO SEND"));
        modeBox = new LinearLayout(this);
        modeBox.setOrientation(LinearLayout.VERTICAL);
        modeBox.addView(modeCard(1, "Phone audio", "Reels, videos, music, games"));
        modeBox.addView(modeCard(2, "Phone audio + mic", "Everything on the phone, plus your voice"));
        modeBox.addView(modeCard(3, "Microphone only", "Just the phone's mic"));
        col.addView(modeBox);
    }

    private void buildOptions(LinearLayout col) {
        col.addView(sectionLabel("OPTIONS"));

        LinearLayout silence = glassRow(18);
        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.addView(text("Silence the phone", 16, Glass.TEXT, true));
        labels.addView(text("Your volume keys control the Mac while streaming", 12.5f, Glass.MUTED, false));
        silence.addView(labels, new LinearLayout.LayoutParams(0, WRAP, 1f));
        silenceSwitch = new Switch(this);
        silenceSwitch.setChecked(prefs.getBoolean("silence", true));
        int[][] states = {{android.R.attr.state_checked}, {}};
        silenceSwitch.setTrackTintList(new ColorStateList(states, new int[]{0xCCC8A04A, 0x44F1E7D3}));
        silenceSwitch.setThumbTintList(new ColorStateList(states, new int[]{0xFFF6E7C1, 0xFFB9AE98}));
        silence.addView(silenceSwitch);
        col.addView(silence, rowParams());

        LinearLayout pub = glassRow(18);
        LinearLayout pubLabels = new LinearLayout(this);
        pubLabels.setOrientation(LinearLayout.VERTICAL);
        pubLabels.addView(text("Public Wi-Fi mode", 16, Glass.TEXT, true));
        pubLabels.addView(text("Use the Mac's pairing code and encrypt the audio. Turn on for shared networks.", 12.5f, Glass.MUTED, false));
        pub.addView(pubLabels, new LinearLayout.LayoutParams(0, WRAP, 1f));
        publicSwitch = new Switch(this);
        publicSwitch.setChecked(prefs.getBoolean("public", false));
        publicSwitch.setTrackTintList(new ColorStateList(states, new int[]{0xCCC8A04A, 0x44F1E7D3}));
        publicSwitch.setThumbTintList(new ColorStateList(states, new int[]{0xFFF6E7C1, 0xFFB9AE98}));
        pub.addView(publicSwitch);
        col.addView(pub, rowParams());

        codeRow = glassRow(18);
        codeField = new EditText(this);
        codeField.setBackground(null);
        codeField.setHint("Pairing code from your Mac (8 digits)");
        codeField.setHintTextColor(0x88A89A82);
        codeField.setTextColor(Glass.ACCENT_HI);
        codeField.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        codeField.setTypeface(Typeface.create("serif", Typeface.BOLD));
        codeField.setLetterSpacing(0.12f);
        codeField.setSingleLine(true);
        codeField.setInputType(InputType.TYPE_CLASS_NUMBER);
        codeField.setImeOptions(EditorInfo.IME_ACTION_DONE);
        codeField.setFilters(new InputFilter[]{new InputFilter.LengthFilter(9)});
        codeField.setText(prefs.getString("code", ""));
        codeField.setPadding(0, dp(4), 0, dp(4));
        codeRow.addView(codeField, new LinearLayout.LayoutParams(0, WRAP, 1f));
        codeRow.setVisibility(publicSwitch.isChecked() ? View.VISIBLE : View.GONE);
        col.addView(codeRow, rowParams());
        publicMode = publicSwitch.isChecked();
        pairCode = digitsOnly(codeField.getText().toString());
        publicSwitch.setOnCheckedChangeListener((b, on) -> {
            publicMode = on;
            codeRow.setVisibility(on ? View.VISIBLE : View.GONE);
            prefs.edit().putBoolean("public", on).apply();
        });

        LinearLayout host = glassRow(18);
        hostField = new EditText(this);
        hostField.setBackground(null);
        hostField.setHint("Mac IP address (optional)");
        hostField.setHintTextColor(0x88A89A82);
        hostField.setTextColor(Glass.TEXT);
        hostField.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        hostField.setSingleLine(true);
        hostField.setImeOptions(EditorInfo.IME_ACTION_DONE);
        hostField.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        hostField.setText(prefs.getString("host", ""));
        hostField.setPadding(0, dp(4), 0, dp(4));
        host.addView(hostField, new LinearLayout.LayoutParams(0, WRAP, 1f));
        col.addView(host, rowParams());

        TextView foot = text("Leave your earphones in the Mac. Android asks you to confirm audio capture every time you start "
                + "(Android 10+). Some apps block capture, such as Spotify and Chrome, and phone calls can't be captured.",
                12, Glass.MUTED, false);
        foot.setPadding(dp(4), dp(16), dp(4), 0);
        col.addView(foot);

        TextView brand = text("btBRIDGE 1.0.0   ·   everything stays on your Wi-Fi", 11, Glass.MUTED, false);
        brand.setGravity(Gravity.CENTER);
        brand.setLetterSpacing(0.06f);
        brand.setPadding(0, dp(26), 0, 0);
        col.addView(brand, new LinearLayout.LayoutParams(MATCH, WRAP));
    }

    // ------------------------------------------------------------ view helpers
    private View modeCard(final int id, String title, String sub) {
        LinearLayout card = glassRow(20);
        LinearLayout labels = new LinearLayout(this);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.addView(text(title, 16.5f, Glass.TEXT, true));
        labels.addView(text(sub, 12.5f, Glass.MUTED, false));
        card.addView(labels, new LinearLayout.LayoutParams(0, WRAP, 1f));
        ImageView check = new ImageView(this);
        check.setImageResource(R.drawable.ic_check);
        check.setColorFilter(Glass.ON_ACCENT);
        check.setPadding(dp(4), dp(4), dp(4), dp(4));
        card.addView(check, new LinearLayout.LayoutParams(dp(26), dp(26)));
        card.setOnClickListener(v -> {
            if (!StreamService.running) selectMode(id);
        });
        cards[id] = card;
        checks[id] = check;
        card.setLayoutParams(rowParams());
        return card;
    }

    private void selectMode(int id) {
        selected = id;
        for (int i = 1; i <= 3; i++) {
            boolean on = i == id;
            cards[i].setBackground(Glass.panel(this, 20, on));
            checks[i].setBackground(on ? Glass.oval(Glass.ACCENT) : Glass.ring(this));
            checks[i].setImageAlpha(on ? 255 : 0);
        }
    }

    private LinearLayout glassRow(float radius) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(18), dp(14), dp(16), dp(14));
        row.setBackground(Glass.panel(this, radius, false));
        return row;
    }

    private LinearLayout.LayoutParams rowParams() {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(MATCH, WRAP);
        lp.topMargin = dp(10);
        return lp;
    }

    private TextView sectionLabel(String s) {
        TextView t = text(s, 11.5f, Glass.MUTED, true);
        t.setLetterSpacing(0.12f);
        t.setPadding(dp(6), dp(26), 0, 0);
        return t;
    }

    private TextView text(String s, float sp, int color, boolean medium) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setTypeface(Typeface.create(medium ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
        return t;
    }

    private int dp(float v) { return Glass.dp(this, v); }

    // ----------------------------------------------------------------- status
    private void setStatus(String s) {
        runOnUiThread(() -> {
            status.setText(s);
            statusHoldUntil = SystemClock.elapsedRealtime() + 7000;     // keep messages visible for a while
        });
    }

    private void setPill(int color, String text) {
        pillDot.setBackground(Glass.oval(color));
        pillText.setText(text);
    }

    private void applyStreamingUi(boolean on) {
        orb.setBackground(Glass.orb(this, on));
        orbIcon.setImageResource(on ? R.drawable.ic_stop : R.drawable.ic_play);
        orbIcon.setColorFilter(on ? Glass.ON_ACCENT : Glass.TEXT);
        modeBox.setAlpha(on ? 0.55f : 1f);
        silenceSwitch.setEnabled(!on);
        publicSwitch.setEnabled(!on);
        codeField.setEnabled(!on);
        hostField.setEnabled(!on);
        if (pulse != null) pulse.cancel();
        halo.setAlpha(0f);
        if (on && ValueAnimator.areAnimatorsEnabled()) {
            pulse = ObjectAnimator.ofPropertyValuesHolder(halo,
                    PropertyValuesHolder.ofFloat(View.SCALE_X, 0.9f, 1.22f),
                    PropertyValuesHolder.ofFloat(View.SCALE_Y, 0.9f, 1.22f),
                    PropertyValuesHolder.ofFloat(View.ALPHA, 0.9f, 0f));
            pulse.setDuration(1800);
            pulse.setRepeatCount(ValueAnimator.INFINITE);
            pulse.setInterpolator(new DecelerateInterpolator());
            pulse.start();
        } else if (on) {
            halo.setAlpha(0.5f);
        }
    }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            boolean on = StreamService.running;
            if (on != lastOn) {
                lastOn = on;
                applyStreamingUi(on);
            }
            boolean held = SystemClock.elapsedRealtime() < statusHoldUntil;
            typedHost = hostField.getText().toString().trim();
            publicMode = publicSwitch.isChecked();
            pairCode = digitsOnly(codeField.getText().toString());
            if (!pairCode.equals(prefs.getString("code", ""))) prefs.edit().putString("code", pairCode).apply();
            if (on) {
                setPill(Glass.ACCENT, "Streaming");
                if (!held) status.setText("Streaming to your Mac. You can close this screen.");
                if (StreamService.blocked) {
                    notice.setText("This app blocks audio capture (Spotify and Chrome do), so your phone's sound is back on. "
                            + "For Spotify: open it on your Mac and pick the Mac under Connect / Devices on your phone.");
                    notice.setVisibility(View.VISIBLE);
                } else {
                    notice.setVisibility(View.GONE);
                }
            } else {
                notice.setVisibility(View.GONE);
                if (reachable) {
                    setPill(Glass.OK, pairState == 3 ? "Connected · secure" : "Connected");
                    if (!held) status.setText((pairState == 3 ? "Securely connected to " : "Connected to ")
                            + (foundName != null ? foundName : "your Mac") + ". Tap the button to start.");
                } else if (pairState == 1) {
                    boolean entered = publicMode && !pairCode.isEmpty();
                    setPill(entered ? Glass.MUTED : Glass.AMBER, entered ? "Pairing" : "Code needed");
                    if (!held) status.setText(entered ? "Checking the pairing code…"
                            : publicMode ? "This Mac needs its pairing code. Enter the 8 digits from its dashboard below."
                            : "This Mac is in public Wi-Fi mode. Turn on Public Wi-Fi mode below and enter its code.");
                } else if (pairState == 2) {
                    setPill(Glass.RED, "Wrong code");
                    if (!held) status.setText("That pairing code doesn't match this Mac. Check the 8 digits on its dashboard.");
                } else if (foundHost != null || !typedHost.isEmpty()) {
                    if (failStreak >= 3) {
                        setPill(Glass.AMBER, "No reply");
                        if (!held) status.setText("Found your Mac, but it isn't answering. Same Wi-Fi? Is btBRIDGE running, and allowed through the Mac firewall?");
                    } else {
                        setPill(Glass.MUTED, "Connecting");
                        if (!held) status.setText("Reaching your Mac…");
                    }
                } else {
                    setPill(Glass.AMBER, "Searching");
                    if (!held) status.setText("Looking for your Mac…");
                }
            }
            ui.postDelayed(this, 1000);
        }
    };

    @Override protected void onResume() { super.onResume(); aurora.setRunning(true); }
    @Override protected void onPause() { aurora.setRunning(false); super.onPause(); }

    // ------------------------------------------------- quick-settings tile autostart
    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        maybeAutostart(intent);
    }

    private void maybeAutostart(Intent i) {
        if (i == null || !i.getBooleanExtra("autostart", false) || StreamService.running) return;
        i.removeExtra("autostart");
        autostartDeadline = SystemClock.elapsedRealtime() + 8000;
        ui.post(autostartTry);
    }

    private final Runnable autostartTry = new Runnable() {
        @Override public void run() {
            if (StreamService.running) return;
            if (foundHost != null || !hostField.getText().toString().trim().isEmpty()) onButton();
            else if (SystemClock.elapsedRealtime() < autostartDeadline) ui.postDelayed(this, 500);
            else setStatus("No Mac found. Is btBRIDGE running on your Mac, on the same Wi-Fi?");
        }
    };

    // --------------------------------------------------------------- actions
    private void onButton() {
        if (StreamService.running) {
            stopService(new Intent(this, StreamService.class));
            setStatus("Stopped");
            return;
        }
        pendingMode = selected == 2 ? "mix" : selected == 3 ? "mic" : "system";
        prefs.edit().putInt("mode", selected).putBoolean("silence", silenceSwitch.isChecked())
                .putString("host", hostField.getText().toString().trim()).apply();

        ArrayList<String> need = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            need.add(Manifest.permission.RECORD_AUDIO);
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            need.add(Manifest.permission.POST_NOTIFICATIONS);
        if (!need.isEmpty()) {
            requestPermissions(need.toArray(new String[0]), REQ_PERMS);
            return;
        }
        proceed();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        if (code != REQ_PERMS) return;
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) proceed();
        else setStatus("Microphone permission is needed (Android also requires it to capture app audio).");
    }

    private static String hostOf(String typed) {
        int c = typed.lastIndexOf(':');
        return c > 0 ? typed.substring(0, c) : typed;
    }

    private static int portOf(String typed) {
        int c = typed.lastIndexOf(':');
        if (c > 0) {
            try { return Integer.parseInt(typed.substring(c + 1)); } catch (NumberFormatException ignored) { }
        }
        return 50004;
    }

    private static String digitsOnly(String s) { return s.replaceAll("[^0-9]", ""); }

    private void proceed() {
        if (publicMode) {
            if (pairCode.isEmpty()) { setStatus("Enter the pairing code shown on your Mac first."); return; }
            if (pairState != 3 || pairKey == null) {
                setStatus(pairState == 2 ? "That pairing code doesn't match this Mac." : "Still checking the pairing code. Try again in a second.");
                return;
            }
        } else if (pairState == 1) {
            setStatus("This Mac is in public Wi-Fi mode. Turn on Public Wi-Fi mode below and enter its code.");
            return;
        }
        String typed = hostField.getText().toString().trim();
        if (!typed.isEmpty()) {
            targetHost = hostOf(typed);
            targetPort = portOf(typed);
        } else if (reachable && reachableHost != null) {
            targetHost = reachableHost;
            targetPort = foundPort;
        } else if (foundHost != null) {
            targetHost = foundHost;
            targetPort = foundPort;
        } else {
            setStatus("No Mac found yet. Is btBRIDGE running on the same Wi-Fi? You can also type the Mac's IP below.");
            return;
        }
        if ("mic".equals(pendingMode)) {
            launch(null, 0);
        } else if (Build.VERSION.SDK_INT < 29) {
            setStatus("Capturing phone audio needs Android 10 or newer. Use “Microphone only”.");
        } else {
            MediaProjectionManager mpm = getSystemService(MediaProjectionManager.class);
            startActivityForResult(mpm.createScreenCaptureIntent(), REQ_PROJECTION);   // Android's gate for audio capture
        }
    }

    @SuppressWarnings("deprecation")
    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        super.onActivityResult(req, result, data);
        if (req != REQ_PROJECTION) return;
        if (result == RESULT_OK && data != null) launch(data, result);
        else setStatus("Capture permission was declined. It is how Android lets an app capture other apps' audio.");
    }

    private void launch(Intent projection, int resultCode) {
        Intent i = new Intent(this, StreamService.class)
                .putExtra("host", targetHost)
                .putExtra("port", targetPort)
                .putExtra("mode", pendingMode)
                .putExtra("resultCode", resultCode)
                .putExtra("muteLocal", silenceSwitch.isChecked());
        if (projection != null) i.putExtra("projection", projection);
        if (publicMode && pairKey != null) i.putExtra("key", pairKey);
        startForegroundService(i);
        prefs.edit().putBoolean("onboarded", true).apply();
        if (guide != null) guide.setVisibility(View.GONE);
        setStatus("Starting…");
    }

    // ------------------------------------------------------- Bonjour discovery
    private void startDiscovery() {
        nsd = (NsdManager) getSystemService(NSD_SERVICE);
        discovery = new NsdManager.DiscoveryListener() {
            @Override public void onDiscoveryStarted(String t) { }
            @Override public void onServiceFound(NsdServiceInfo info) { resolve(info); }
            @Override public void onServiceLost(NsdServiceInfo info) { foundHost = null; candidates.clear(); reachable = false; }
            @Override public void onDiscoveryStopped(String t) { }
            @Override public void onStartDiscoveryFailed(String t, int c) { setStatus("Auto-discovery unavailable. Type the Mac's IP below."); }
            @Override public void onStopDiscoveryFailed(String t, int c) { }
        };
        try { nsd.discoverServices(SERVICE_TYPE, NsdManager.PROTOCOL_DNS_SD, discovery); }
        catch (Exception e) { setStatus("Auto-discovery unavailable. Type the Mac's IP below."); }
    }

    @SuppressWarnings("deprecation")
    private synchronized void resolve(NsdServiceInfo info) {
        if (resolving) return;
        resolving = true;
        nsd.resolveService(info, new NsdManager.ResolveListener() {
            @Override public void onResolveFailed(NsdServiceInfo i, int code) { resolving = false; }
            @Override public void onServiceResolved(NsdServiceInfo i) {
                resolving = false;
                InetAddress a = i.getHost();
                if (a == null) return;
                foundHost = a.getHostAddress();
                foundName = i.getServiceName();
                candidates.clear();
                candidates.add(foundHost);
                byte[] ips = i.getAttributes().get("ips");
                if (ips != null) {
                    for (String ip : new String(ips).split(",")) {
                        ip = ip.trim();
                        if (!ip.isEmpty() && !candidates.contains(ip)) candidates.add(ip);
                    }
                }
                byte[] udp = i.getAttributes().get("udp");
                if (udp != null) {
                    try { foundPort = Integer.parseInt(new String(udp)); } catch (NumberFormatException ignored) { }
                }
            }
        });
    }

    // ------------------------------------------------------- presence handshake
    /**
     * Sends a small hello to the Mac every ~2 s and waits for its answer, trying each advertised address.
     * In public Wi-Fi mode the hello is sealed with the pairing code, so a right answer proves the code is right.
     */
    private void startPresence() {
        if (presence != null) return;
        presenceRun = true;
        presence = new Thread(() -> {
            DatagramSocket sock = null;
            PairingCrypto.Sealer sealer = null;
            int id = 0, idx = 0;
            try {
                sock = new DatagramSocket();
                while (presenceRun) {
                    if (StreamService.running) {                       // audio is flowing, no need to ping
                        reachable = true;
                        failStreak = 0;
                        Thread.sleep(1000);
                        continue;
                    }
                    String typed = typedHost;
                    List<String> targets = new ArrayList<>();
                    int port;
                    if (!typed.isEmpty()) { targets.add(hostOf(typed)); port = portOf(typed); }
                    else { targets.addAll(candidates); port = foundPort; }
                    if (targets.isEmpty()) {
                        reachable = false;
                        failStreak = 0;
                        pairState = 0;
                        Thread.sleep(700);
                        continue;
                    }

                    // Once the Mac's salt is known, derive the key from the code (slow, only when it changes).
                    byte[] salt = pairSalt;
                    String code = pairCode;
                    if (publicMode && !code.isEmpty() && salt != null) {
                        String tag = code + ":" + PairingCrypto.hex(salt);
                        if (!tag.equals(keyFor)) {
                            pairKey = PairingCrypto.deriveKey(code, salt);
                            keyFor = tag;
                            sealer = new PairingCrypto.Sealer(pairKey);
                        }
                    } else {
                        sealer = null;
                        pairKey = null;
                        keyFor = "";
                    }

                    String host = targets.get(idx % targets.size());
                    int result = ping(sock, host, port, id++ & 0x7F, sealer, sealer != null ? pairKey : null);
                    switch (result) {
                        case 1:                                        // accepted, plain
                        case 4:                                        // accepted, sealed
                            reachable = true;
                            reachableHost = host;
                            failStreak = 0;
                            pairState = result == 4 ? 3 : 0;
                            Thread.sleep(2000);
                            break;
                        case 2:                                        // the Mac wants a code (or we are still learning its salt)
                            reachable = false;
                            failStreak = 0;
                            pairState = 1;
                            Thread.sleep(sealer == null && publicMode && !pairCode.isEmpty() ? 150 : 1500);
                            break;
                        case 3:                                        // the Mac could not open our hello: wrong code
                            reachable = false;
                            failStreak = 0;
                            pairState = 2;
                            Thread.sleep(1500);
                            break;
                        default:
                            reachable = false;
                            failStreak++;
                            idx++;
                            break;
                    }
                }
            } catch (InterruptedException ignored) {
            } catch (Exception ignored) {
            } finally {
                if (sock != null) sock.close();
            }
        }, "btbridge-presence");
        presence.start();
    }

    /** 0 = no answer, 1 = accepted (plain), 2 = Mac needs a code, 3 = wrong code, 4 = accepted (sealed). */
    private int ping(DatagramSocket sock, String host, int port, int id, PairingCrypto.Sealer sealer, byte[] keyBytes) {
        try {
            byte[] name = Build.MODEL.getBytes(StandardCharsets.UTF_8);
            int n = Math.min(name.length, 32);
            byte[] hello = new byte[4 + n];
            hello[0] = 2; hello[1] = 3; hello[2] = (byte) n; hello[3] = (byte) id;
            System.arraycopy(name, 0, hello, 4, n);
            byte[] out = sealer != null ? sealer.seal(hello, hello.length) : hello;
            sock.send(new DatagramPacket(out, out.length, InetAddress.getByName(host), port));
            byte[] in = new byte[128];
            long end = SystemClock.elapsedRealtime() + 900;
            while (SystemClock.elapsedRealtime() < end) {
                DatagramPacket reply = new DatagramPacket(in, in.length);
                sock.setSoTimeout((int) Math.max(50, end - SystemClock.elapsedRealtime()));
                sock.receive(reply);
                byte[] pkt = java.util.Arrays.copyOf(in, reply.getLength());
                boolean sealedReply = false;
                if (pkt.length > 0 && pkt[0] == PairingCrypto.ENVELOPE) {
                    if (keyBytes == null) continue;
                    pkt = PairingCrypto.open(keyBytes, pkt, pkt.length);
                    if (pkt == null) continue;
                    sealedReply = true;
                }
                if (pkt.length < 4 || pkt[0] != 2 || pkt[1] != 4) continue;
                int flags = pkt[2] & 0xFF;
                if (pkt.length >= 20) pairSalt = java.util.Arrays.copyOfRange(pkt, 4, 20);
                if ((flags & 4) != 0 && sealer != null) return 3;       // wrong code
                if (pkt[3] != (byte) id) continue;
                if ((flags & 2) != 0) return sealedReply ? 4 : 1;
                return 2;
            }
        } catch (Exception e) {
            return 0;
        }
        return 0;
    }

    @Override
    protected void onDestroy() {
        presenceRun = false;
        if (presence != null) presence.interrupt();
        ui.removeCallbacks(tick);
        if (pulse != null) pulse.cancel();
        try { if (nsd != null && discovery != null) nsd.stopServiceDiscovery(discovery); } catch (Exception ignored) { }
        super.onDestroy();
    }
}
