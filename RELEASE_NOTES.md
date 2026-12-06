## btBRIDGE 1.0.0

Play your Android phone's audio through the wired earphones plugged into your Mac. No dongle swapping, no Bluetooth.

**What's in this release**
- **Mac app**: menu bar app plus a dashboard window (live status, output picker, latency 10-50 ms, gain knob, Start at login, QR code)
- **Android app**: phone audio, phone audio + mic, or mic only; keeps streaming with the screen off; Quick Settings tile
- Silence the phone while streaming; the phone's volume keys control your Mac
- Finds your Mac automatically (Bonjour), with a real two-way "Connected" check before you start
- **Public Wi-Fi mode**: 8-digit pairing code, encrypted audio, guess limiting
- Everything stays on your local Wi-Fi: no account, no cloud

**Install**
- **Android**: download `btBRIDGE-1.0.0.apk`, allow "Install unknown apps" when asked, install.
- **Mac**: download `btBRIDGE-mac-v1.0.0.zip`, unzip, right-click `Install btBRIDGE.command` -> Open. Needs [Homebrew](https://brew.sh).
- Verify downloads with `SHA256SUMS.txt`.

**Good to know**
- Android 10+ and a Mac on the same Wi-Fi. No iPhone support (use AirPlay to your Mac instead).
- Apps that forbid audio capture stay silent (Spotify, Chrome, some DRM apps). For Spotify use Spotify Connect to your Mac.
- Phone calls can't be captured. Audio is mono for now.
- The apps are not signed by Apple or Google, so your OS will show a one-time warning. See the README.
