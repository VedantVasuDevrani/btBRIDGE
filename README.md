DEMO VIDEO (Showing Mac & Mobile POV while connecting with BtBRIDGE)
https://github.com/user-attachments/assets/5ddc3f64-735b-4c4c-9c38-004f75dab20e

# 🎧 btBRIDGE

**Play your phone's audio through the wired earphones that are plugged into your laptop.**

## Why this exists

I switched from wireless earphones (the kind with dual-device connection) to wired ones. The catch: the moment I wanted to
hear something from my phone, like a reel or a video, I had to dig out the USB-C to 3.5 mm dongle, pull the cable out of the
laptop, plug it into the phone, and then do the whole thing again to go back to the laptop.

btBRIDGE removes that. **Leave the earphones in the laptop.** The phone streams its audio over Wi-Fi and the laptop plays it
through the same jack. Nothing to unplug, and nothing to switch back: when the phone stops, laptop audio just carries on.

It is for a very specific audience (people who use wired earphones with a laptop and keep reaching for their phone). If that is
you, you will get it the first time you use it.

> The name: "bridge" because it bridges phone and laptop. It runs over **Wi-Fi**, not Bluetooth, because macOS does not let
> third-party apps receive Bluetooth audio (A2DP sink).

## Download

Get the latest files from the **[Releases page](../../releases/latest)**:

| File | What it is |
|---|---|
| `btBRIDGE-1.0.0.apk` | the Android app |
| `btBRIDGE-mac-v1.0.0.zip` | the Mac app and its installer |
| `SHA256SUMS.txt` | checksums to verify your downloads |

- **Android:** open the APK on your phone and allow *Install unknown apps* for the app you opened it from. Google Play Protect may warn
  about an app it hasn't seen before; this is a free, unsigned hobby build, so tap *More details -> Install anyway* only if you trust the source.
- **Mac:** unzip, then **right-click `Install btBRIDGE.command` -> Open** (macOS asks you to confirm because the file came from the internet).
  Needs [Homebrew](https://brew.sh). Afterwards open btBRIDGE with Cmd+Space.

## How it feels in daily use

1. Earphones stay in the Mac. btBRIDGE sits in the menu bar (`🎧 btBRIDGE`) and can start at login.
2. On the phone, swipe down and tap the **btBRIDGE** tile (or open the app) and confirm Android's capture prompt.
3. Whatever the phone plays (reels, videos, music, games) comes out of the laptop's earphones and the phone itself is silent. Use the Mac's volume keys (or the phone's) to change the volume. Tap the tile again to stop.

If the laptop is playing something too, both sounds mix; there is no "exclusive" mode.

## Volume: the phone stays silent, the Mac is in charge

- **Phone silent.** In the Android app, "Silence the phone while streaming" (on by default) turns the phone's media volume to 0
  while btBRIDGE runs and restores it when you stop. Android's audio capture is taken before the speaker volume, so the Mac
  still receives full-level audio. Ringtones, alarms and notifications are not affected.
- **Phone volume keys control the Mac.** While streaming, the phone's volume buttons (screen on or off) are sent to the Mac and
  step the Mac's real output volume.
- **Mac volume keys control it too.** btBRIDGE plays through the Mac's normal output, so the keyboard volume keys, the menu bar
  slider and the phone buttons all move the same volume. The btBRIDGE menu only has a fine-tune *Extra Gain* (100 % by default).
- The sound device is opened only while your phone is streaming and released a few seconds after it stops, so btBRIDGE does not
  touch other Mac audio while idle, and it picks up the earphones if you plugged them in after launching.

If the Mac goes silent when the phone volume is 0, your phone's Android version captures after the volume stage: untick
"Silence the phone" in the app and use the phone's volume keys normally.

## "Connected" really means connected

While the phone app is open it sends a tiny hello to the Mac every ~2 s and the Mac answers. So:

| Phone shows | Mac dashboard shows | Meaning |
|---|---|---|
| Searching | Waiting | The phone has not found the Mac yet |
| Connecting | Waiting | Found over Bonjour, trying to reach it |
| **No reply** | Waiting | Found, but packets don't get through (see below) |
| **Connected** (green) | **Connected** (green) | A real round trip works; tap Start |
| **Streaming** (gold) | **Streaming** (gold) | Audio is flowing |

The Mac advertises every one of its addresses and the phone tries each, so a VPN or a second network adapter can no longer
send it to the wrong one.

**Phone says "No reply" or the Mac stays on Waiting:**
1. Same Wi-Fi? Guest networks and some routers isolate devices from each other (try your phone's hotspot).
2. macOS firewall: System Settings -> Network -> Firewall. If it is on, click **Allow** when macOS asks about Python/btBRIDGE, or
   allow it under *Options*. To test, turn the firewall off briefly.
3. System Settings -> Privacy & Security -> **Local Network**: make sure btBRIDGE (or Terminal) is switched on.
4. Type the Mac's IP address into the phone app's address box.

## Design

One look on every screen (Mac dashboard, phone web page, Android app, icons), inspired by classic amplifier hardware: black vinyl
`#0C0B0A`, brass `#C8A04A` / polished brass `#E2C27D`, cream text `#F1E7D3`, tan secondary text `#A89A82`, with a pilot-lamp green
`#8BC48A` for "connected" and a glowing gold lamp for "streaming". Surfaces are translucent dark glass with brass hairlines and
a fine grain; the Mac dashboard has a brass rotary knob for extra gain. The dashboard fits on one screen when the window is large
(three columns, no scrolling) and stacks into one scrollable column on small windows.

## What it can and can't do

| | |
|---|---|
| ✅ Phone audio from apps (reels, YouTube, music, games) on Android 10+ | Android app, runs in the background, survives screen-off |
| ✅ Phone microphone | Android app or the web page |
| ⚠️ Apps that block capture | **Spotify and Chrome** forbid capture, as do some DRM video apps. That is the app's choice, and btBRIDGE detects it (see below). Apps reported to work include YouTube, YouTube Music, Amazon Music, Deezer and Apple Music |
| ❌ **Phone calls** | Android does not let any app capture call audio, and your earphone mic is not wired to the phone. Not possible with this approach |
| ❌ iPhone phone-audio capture | iOS does not allow it. Use AirPlay to the Mac instead (see *Alternatives*) |

## Architecture

```
┌────────────────────────────┐              ┌───────────────────────────────────────────┐
│ PHONE                      │              │ MAC (menu bar app)                        │
│                            │              │                                           │
│ btBRIDGE Android app       │ UDP, 10 ms   │ network (UDP / WebSocket)                 │
│   - phone audio            │ PCM packets  │    |                                      │
│     (reels, videos, music) │ ---------->  │    v                                      │
│   - mic (optional)         │ WebSocket    │ jitter buffer: reorder, conceal           │
│                            │              │    |                                      │
│ or: web page (mic only)    │              │    v                                      │
│                            │              │ CoreAudio  ->  3.5 mm jack  ->  earphones │
└────────────────────────────┘              └───────────────────────────────────────────┘

   Both sides find each other automatically: the Mac advertises _btbridge._tcp over Bonjour (mDNS)
   and shows a QR code for the web page.
```

### Packet format (identical on WebSocket and UDP)

| bytes | field |
|-------|-------|
| 0 | protocol version (`1`) |
| 1 | channels (`1` or `2`) |
| 2–3 | sample rate ÷ 100, uint16 LE (`480` → 48 kHz) |
| 4–7 | sequence number, uint32 LE |
| 8… | interleaved signed 16-bit LE PCM, normally 10 ms |

Raw PCM was chosen over Opus on purpose: on a LAN, 48 kHz mono PCM16 is only ~770 kbps, and skipping a codec
removes encoder/decoder delay (Opus adds 5–20 ms) and the native dependencies that come with it.

## Install in one double-click (Mac)

1. Unzip btBRIDGE, then **right-click `Install btBRIDGE.command` -> Open** (the first time macOS asks you to confirm).
2. It installs the audio components, builds the app, and opens it. You need [Homebrew](https://brew.sh) installed first.
3. From then on open **btBRIDGE** with Cmd+Space.

Prefer the Terminal? Use the steps below.

## Quick start

```bash
cd btBRIDGE
./setup.sh          # Homebrew portaudio + .venv + pip install
./run.sh            # menu bar app   (./run.sh --cli for the terminal version)
```

1. Plug headphones into the Mac. The receiver picks the "Headphones" output automatically
   (or choose one in **🎧 btBRIDGE → Output Device**).
2. Optional: menu → **Start at Login**, so the Mac is always ready.
3. A QR code is printed in the terminal, and **Show QR Code for Phone…** in the menu opens it as an image.
4. Scan it with the phone (same Wi-Fi), accept the certificate warning once, tap **Start**, allow the microphone.

### Terminal mode

```bash
./run.sh --cli                     # status line with latency, bitrate, loss
./run.sh --cli --latency 30        # jitter-buffer floor: 20 | 30 | 50 ms
./run.sh --list-devices            # show output devices
./run.sh --device "External Headphones" --volume 0.6
```

## Permissions on first launch

| Prompt | Where | What to do |
|--------|-------|-----------|
| **Local Network** (macOS 15+) | Mac | Click **Allow** for Terminal / iTerm (or for `btBRIDGE.app` once bundled). Needed for Bonjour and for phones to reach the Mac. If you clicked *Don't Allow*: System Settings → Privacy & Security → Local Network. |
| **"Accept incoming network connections?"** | Mac | Click **Allow**. The firewall asks the first time Python/btBRIDGE opens a listening port. |
| **Microphone** | **Phone only** | The Mac never records anything, so it needs **no** microphone permission. The phone browser (or Android app) asks to use its mic. |
| Notifications (Android 13+) | Phone | Allow, so the foreground-service notification is visible. |
| Certificate warning | Phone | Browsers expose the mic only on HTTPS. Tap through once, or install the btBRIDGE CA (below). |

### Remove the certificate warning permanently (optional)

On first run the Mac creates a private CA and signs a server certificate for its current IP addresses.
Install the CA once and every future launch is warning-free, even when your IP changes:

- Menu → **Reveal Phone Certificate (AirDrop it)** → AirDrop `ca.pem` to the phone, *or* open `https://<mac-ip>:8443/ca.crt` on the phone.
- **iPhone:** Settings → *Profile Downloaded* → Install, then Settings → General → About → **Certificate Trust Settings** → enable *btBRIDGE Local CA*.
- **Android:** Settings → Security → Encryption & credentials → Install a certificate → **CA certificate**.

The CA key never leaves `~/Library/Application Support/btBRIDGE/`. Only install it on your own devices.

## Audio modes: mic, mic + background, background only

| Sender | Mic only | Mic + background | Background only | Keeps going when closed / screen off |
|--------|:---:|:---:|:---:|:---:|
| **Android app** (`sender_android/`) | ✅ | ✅ | ✅ *Phone audio*, Android 10+ | ✅ foreground service + notification |
| Web sender, desktop browser | ✅ | ✅ *Mic + tab* | ✅ *Tab audio* (Chrome/Edge) | ❌ page must stay open |
| Web sender, iPhone / Android browser | ✅ | ❌ | ❌ | ❌ keep the screen on |
| Kivy app (`sender_native/`) | ✅ | ❌ | ❌ | ✅ |
| iPhone | use AirPlay (below) | – | – | – |

"Background" means audio other apps are playing (Spotify, YouTube, games…). No phone browser can capture it, and no browser
can keep streaming once it is closed – that's an OS limit, not something a web page can work around. That is why the Android app exists.

### Android app (all three modes, background streaming)

It is a plain Android Studio project (Java, no extra libraries).

1. Install [Android Studio](https://developer.android.com/studio), choose **Open**, and select the `sender_android` folder. Let Gradle sync.
2. Enable *Developer options → USB debugging* on the phone, plug it in, press **Run ▶**.
3. Start the receiver on the Mac, then open the app. It finds the Mac over Bonjour ("Found …" appears at the top); type the Mac's IP only if your Wi-Fi blocks multicast.
4. Pick a mode and tap **Start streaming**:
   - *Phone audio* (default) – what the phone is playing. Android shows its **screen-capture** prompt; accept it, that is how Android gates capturing other apps' audio (nothing about your screen is sent).
   - *Phone audio + microphone* – the same, plus the phone's mic mixed in.
   - *Microphone only* – no capture prompt.
5. **Optional – one-tap switch:** edit the Quick Settings tiles (pencil icon in the shade) and drag the **btBRIDGE** tile in. Tapping it opens the app, which starts streaming in your last-used mode as soon as it finds the Mac.
6. Close the app or lock the phone. Streaming continues; use **Stop** in the notification (or in the app) to end it.

Notes and limits:
- App audio needs **Android 10+**. Apps can opt out of being captured (many DRM video/music apps do), and those stay silent.
- In *mix* mode use headphones on the phone, otherwise the mic also hears the phone's speaker.
- The Mac's address is resolved when you tap Start; if the Mac's IP changes, stop and start again.
- The service holds a Wi-Fi low-latency lock and a CPU wake lock while streaming, which keeps latency down; expect some extra battery use.

> **Status:** I couldn't compile or run this Android project while writing it (no Android SDK available). It follows the
> standard APIs (`AudioPlaybackCapture`, `MediaProjection`, foreground-service types), but expect to fix small compile or
> device-specific issues on first build.

### Kivy sender (mic only)

`sender_native/` also contains a Kivy app and a desktop CLI that share one UDP sender. The CLI is handy for testing without a phone:

```bash
cd sender_native
pip install zeroconf sounddevice
python sender_cli.py --tone                 # 440 Hz test tone, auto-discovers the Mac
python sender_cli.py --host 192.168.1.20    # capture this computer's default input
```

The Kivy app (`buildozer android debug deploy run`) only does microphone streaming; its Android path is untested too.
Prefer `sender_android/` on a phone.

## Open it like a normal Mac app (no Terminal)

> **Keep the folder out of Downloads, Desktop and Documents.** macOS stops apps opened from Finder or Spotlight from reading those
> folders (the log shows `Operation not permitted`), even though Terminal can. Put the project in your home folder, e.g.
> `~/btBRIDGE`, then run `./setup.sh` and `./make_app.sh` there. `make_app.sh` refuses to build from a protected folder and
> prints the commands to move it.

After `./setup.sh` has run once, build the launcher app:

```bash
cd ~/btBRIDGE
./make_app.sh
```

This creates `~/Applications/btBRIDGE.app` with a rounded icon.

- **Click the icon** (Spotlight: Cmd+Space, `btBRIDGE`; or Launchpad, Finder, Dock). btBRIDGE starts and its **dashboard window** opens.
- **Click the icon again** while it is running and the dashboard simply comes back. It never starts a second copy.
- **Closing the dashboard window does not quit btBRIDGE.** It keeps running in the menu bar (`🎧 btBRIDGE -> Open Dashboard` brings the window back). Use **Quit** in the dashboard or the menu to stop it.
- **Start automatically:** tick **Start at login** in the dashboard (or the menu). After a restart it runs silently, without opening a window.
- **Logs:** `~/Library/Logs/btBRIDGE.log`. If it ever fails to start you get an alert with the reason.
- The app is a small launcher that points at this folder, so if you move or rename the folder, run `./make_app.sh` again, and don't delete the folder.
- Prefer a Terminal window? Double-click `Start btBRIDGE.command`.

### The dashboard

A glass-style window (own window in Brave/Chrome/Edge if installed, otherwise your default browser) at
`http://127.0.0.1:8480` showing live status (connected phone, delay in ms, bitrate, buffer, gaps), the output device picker,
latency mode (10/20/30/50 ms), extra gain and mute, Start at login, the QR code for the phone web sender, and Quit.

The dashboard window uses your browser's own Dock icon. For a btBRIDGE icon of its own, open `http://127.0.0.1:8480` in a normal
Brave/Chrome/Edge tab and use the browser's *Install* option (address-bar install icon, or menu -> Save and share -> Install);
the dashboard ships a manifest and icons for this.

It is reachable **from this Mac only**: it listens on the loopback address, rejects requests with a foreign `Host` header,
and only accepts changes sent by the page itself.

For a fully self-contained `.app` that doesn't depend on this folder, see *Build a standalone .app* below.

## Build a standalone `.app` (no paid certificate)

```bash
./build_app.sh              # py2app  → dist/btBRIDGE.app
./build_app.sh pyinstaller  # alternative bundler
open dist/btBRIDGE.app
```

The script ad-hoc signs the bundle (`codesign --sign -`), which is enough to run it on the Mac that built it (Apple Silicon
requires some signature). Moving it to another Mac may require `xattr -dr com.apple.quarantine btBRIDGE.app` or
right-click → Open. `LSUIElement` is set, so there is no Dock icon, and the Info.plist declares `NSLocalNetworkUsageDescription`
and `NSBonjourServices`.

## Latency

**Where the <40 ms target applies.** The receiver aims for under 40 ms from *packet arrival to sound at the headphone jack*:
jitter-buffer depth (20–30 ms) plus the CoreAudio output buffer (~10 ms). The menu bar shows this live
(`🎧 btBRIDGE 28 ms`, with the buffer/output split in the dropdown). End-to-end latency also includes the phone's
capture path and Wi-Fi, which the Mac can't control.

| Stage | Typical | How I know |
|-------|--------:|------------|
| Phone capture (10 ms frame + OS input buffer) | 20–40 ms | estimate; varies a lot by phone and browser |
| Wi-Fi transit | 2–10 ms | estimate; varies with congestion |
| **Receiver jitter buffer** | **10–25 ms** | **simulated below** |
| CoreAudio output | ~10 ms | PortAudio reports the real value in the menu |
| **End to end** | **≈ 50–90 ms** | sum of the above, *not* measured on hardware |

That is fine for music and podcasts but **not lip-sync-tight for video** – use the *Safe* / *Low latency* modes to trade
robustness against delay.

### Simulated receiver latency (`python tools/benchmark.py sim`)

300 s of 10 ms packets per row through the real `JitterBuffer` code with synthetic network delay, spikes and loss, in virtual
time. "Latency" = buffer depth + an assumed 10 ms output stage. *Events* = concealed 10 ms frames + underruns per minute (includes
the packets the simulated network really dropped).

| Network profile | Mode (floor) | Mean | p95 | Max | Events/min |
|---|---:|---:|---:|---:|---:|
| Wired / quiet | 20 ms | 22.5 | 25.0 | 25.0 | 0 |
| Wired / quiet | 50 ms | 52.5 | 55.0 | 55.0 | 0 |
| Good Wi-Fi (3 ms ± 1.5, 0.2 % loss, rare 8–25 ms spikes) | 20 ms | 26.8 | 35.0 | 40.0 | 33 |
| Good Wi-Fi | 30 ms | 31.1 | 35.0 | 35.0 | 23 |
| Good Wi-Fi | 50 ms | 56.1 | 60.0 | 60.0 | 15 |
| Busy Wi-Fi (5 ms ± 4, 1 % loss, 2 % spikes up to 60 ms) | 20 ms | 40.4 | 50.0 | 50.0 | 137 |
| Busy Wi-Fi | 50 ms | 55.4 | 60.0 | 60.0 | 98 |

Real traffic through the running server on one machine (`python tools/benchmark.py loopback`, null audio device):
UDP and WebSocket each sustained ~770 kbps with 0 lost / 0 late packets, WebSocket round trip 0.2 ms.
Run `python tools/benchmark.py loopback` and `python -m unittest discover -s tests` yourself; add your own
Mac + phone measurements here.

## Why Wi-Fi and not Bluetooth? (latency)

Bluetooth would make the delay **worse**, not better:

| Link | Typical audio delay |
|------|--------------------:|
| Classic Bluetooth audio (SBC / AAC) | 100-250 ms |
| Bluetooth with low-latency codecs (aptX LL, LE Audio) | 40-80 ms, but both ends must support it, and macOS cannot act as a Bluetooth audio receiver for apps |
| **btBRIDGE over 5 GHz Wi-Fi** | **about 50-90 ms end to end (estimate; the Mac side is 15-30 ms)** |

A custom Bluetooth data link would also be limited to a few hundred kbps (so it would need a codec, adding delay) and would need
Bluetooth permissions and drivers on the Mac. Wi-Fi is already the faster path.

What actually lowers latency:
1. Use **5 GHz Wi-Fi**, and put the phone and Mac on the same band, ideally near the router.
2. Menu bar -> **Latency Mode** -> **Ultra low (10 ms)** on a clean network, **Low latency (20 ms)** otherwise. If you hear crackling, step it up.
3. Keep the phone's Wi-Fi awake: the Android app already holds a low-latency Wi-Fi lock and runs its audio threads at audio priority.
4. A USB cable would be the lowest-latency link of all, but it is not wireless, so btBRIDGE does not use it.

## Troubleshooting

- **Phone can't open the page** – same Wi-Fi? Some routers isolate clients ("AP/client isolation"); disable it or use a hotspot from the phone/Mac. Check the Mac firewall prompt was allowed.
- **No sound** – menu → *Output Device*; make sure headphones are seen (**Refresh Audio Devices**). Check Volume/Mute.
- **Crackling** – switch *Latency Mode* to Balanced/Safe; 5 GHz Wi-Fi beats 2.4 GHz.
- **Mic button says "couldn't start"** – the page must be `https://`; allow the microphone for the site in the browser settings.
- **Spotify still plays on the phone's speaker** – Spotify forbids other apps from capturing its audio, and Android enforces that, so btBRIDGE cannot receive it. btBRIDGE notices (music is playing but nothing is captured for ~4 s), gives the phone its sound back and shows a notice; when you switch to an app that can be captured it silences the phone again. To hear Spotify on the Mac's earphones, use **Spotify Connect**: open Spotify on the Mac, sign in to the same account, then on the phone tap the *Devices* icon in the player and pick your Mac. The Mac plays it directly (better quality and no streaming delay), and the phone is only the remote.

- **Native sender can't find the Mac** – multicast is often filtered; type the Mac's IP in the app or use `--host`.
- **Port in use** – `./run.sh --port 8444 --udp-port 50005`.

## Alternatives worth knowing

- **iPhone/iPad → Mac, system audio:** macOS (Monterey+) is an **AirPlay receiver**. Enable *System Settings → General → AirDrop & Handoff → AirPlay Receiver*, then pick the Mac from Control Center on the iPhone. Plays any app's audio through the Mac's headphone jack.
- **Android system audio → Mac:** [scrcpy](https://github.com/Genymobile/scrcpy) 2.0+ forwards device audio (Android 11+) over USB: `scrcpy --no-video --audio-codec=raw`.

btBRIDGE's niche is *mic / line-in style streaming* and an open, hackable pipeline.

## Public Wi-Fi mode (pairing code)

btBRIDGE has two modes. You choose per network, on the Mac and on the phone:

| | Mac | Phone | What happens |
|---|---|---|---|
| **Home Wi-Fi** (default) | *Public Wi-Fi mode* **off** | *Public Wi-Fi mode* **off** | No code, nothing to type. Anyone on that network could stream to the Mac, which is fine at home. |
| **Public / shared Wi-Fi** | *Public Wi-Fi mode* **on** | *Public Wi-Fi mode* **on**, code entered | Only phones that know the Mac's 8-digit code can connect. Audio from the Android app is encrypted. |

- **Mac:** dashboard -> *Pairing* card (or menu bar -> *Public Wi-Fi Mode*). The 8-digit code is shown there; **New code** makes a fresh one and
  every phone has to enter it again.
- **Android app:** switch on *Public Wi-Fi mode*, type the 8 digits. The status pill says **Connected · secure** once the code checks out,
  or **Code needed / Wrong code** when it does not.
- **Phone web page:** when the Mac is in public mode the page asks for the code the first time and remembers it (a token, not the code).
- If the Mac is in public mode and your phone is not, the app tells you exactly that.

How it works: the code plus a random salt gives a key (PBKDF2-HMAC-SHA256, 150 000 rounds). Every Android packet (audio, volume keys,
hello) is sealed with AES-256-GCM, and packets that don't decrypt are dropped. The web page sends the code once over HTTPS and gets a 24-hour
token the WebSocket must present. Wrong guesses are limited to 8 per minute per address. The code is stored in
`~/Library/Application Support/btBRIDGE/settings.json` (owner-only permissions).

**What this does and doesn't give you**
- It stops strangers on a shared network from playing audio on your Mac or sending volume commands, and it keeps your Android audio
  (including the microphone) private from other people on that Wi-Fi.
- It is a pairing code, not a full security audit. Someone who records your packets could try guessing the 8 digits offline; each guess costs
  150 000 hashing rounds, which makes that slow but not impossible. Regenerate the code if in doubt.
- The Bonjour listing and the phone's model name in the hello message are visible to the network. Nothing here replaces a VPN on hostile networks.
- The web page uses the Mac's own certificate; install the btBRIDGE CA on your phone once (see above) instead of tapping through warnings
  on a network you don't trust.

Home mode has no authentication and no encryption on the UDP path. Only one sender plays at a time; a second sender is ignored while the first is active.

## Project layout

```
btBRIDGE/
├── README.md
├── requirements.txt            requirements-build.txt
├── setup.sh                    brew + venv setup
├── run.sh                      launch from the venv
├── Install btBRIDGE.command    one-double-click installer
├── make_app.sh                 builds ~/Applications/btBRIDGE.app (double-click launcher)
├── Start btBRIDGE.command      double-click to run in a Terminal window
├── build_app.sh                py2app / PyInstaller → dist/btBRIDGE.app (ad-hoc signed)
├── setup_py2app.py             py2app recipe + Info.plist keys
├── receiver.py                 entry point: menu bar app or --cli
├── btbridge/
│   ├── config.py               constants + persisted settings
│   ├── protocol.py             packet format, PCM decode/resample
│   ├── jitter.py               adaptive sequence-aware jitter buffer
│   ├── audio_out.py            CoreAudio output, device selection, volume/mute
│   ├── engine.py               network → buffer → output glue + stats
│   ├── server.py               HTTPS + WebSocket + UDP (asyncio thread)
│   ├── panel.py                local dashboard server (127.0.0.1 only) + window opener
│   ├── certs.py                local CA + server certificate
│   ├── discovery.py            Bonjour advertisement
│   ├── pairing.py              pairing code: AES-GCM envelope, PBKDF2 key, tokens, guess limiter
│   ├── netutil.py              IP discovery, QR codes
│   ├── menubar.py              rumps UI
│   └── web/                    index.html + sender.js + worklet.js (phone page), panel.html (dashboard), icons
├── sender_android/             Android Studio app: mic / mic+app audio / app audio, foreground service
│   └── app/src/main/{AndroidManifest.xml, java/dev/btbridge/sender/{MainActivity,StreamService}.java}
├── sender_native/              desktop CLI sender + Kivy mic-only app
│   ├── sender_core.py  sender_cli.py   (sender_cli.py --code "4821 7305" for public mode)  main.py  service.py  buildozer.spec  requirements.txt
├── tools/                      benchmark.py  make_icons.py
└── tests/test_core.py
```

## License

MIT
