[app]
title = btBRIDGE Sender
package.name = btbridgesender
package.domain = dev.btbridge
source.dir = .
source.include_exts = py
version = 1.0.0
requirements = python3,kivy==2.3.0,pyjnius,android,zeroconf,ifaddr
orientation = portrait
fullscreen = 0
services = btBRIDGE:service.py:foreground:sticky
android.permissions = RECORD_AUDIO,INTERNET,CHANGE_WIFI_MULTICAST_STATE,ACCESS_WIFI_STATE,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MICROPHONE,POST_NOTIFICATIONS,WAKE_LOCK
android.api = 34
android.minapi = 26
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
