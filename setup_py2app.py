"""py2app build recipe:  python setup_py2app.py py2app   (or ./build_app.sh)"""
from setuptools import setup

OPTIONS = {
    "argv_emulation": False,
    "packages": ["btbridge", "rumps", "sounddevice", "_sounddevice_data", "zeroconf", "ifaddr", "aiohttp",
                 "multidict", "yarl", "aiosignal", "frozenlist", "numpy", "cryptography", "cffi", "qrcode", "PIL"],
    "includes": ["asyncio", "ssl", "json"],
    "plist": {
        "CFBundleName": "btBRIDGE",
        "CFBundleDisplayName": "btBRIDGE",
        "CFBundleIdentifier": "dev.btbridge.app",
        "CFBundleShortVersionString": "1.0.0",
        "LSUIElement": True,                       # menu bar only, no Dock icon
        "NSLocalNetworkUsageDescription":
            "btBRIDGE receives audio from your phone over your local Wi-Fi network.",
        "NSBonjourServices": ["_btbridge._tcp"],
    },
}

setup(app=["receiver.py"], options={"py2app": OPTIONS}, setup_requires=["py2app"])
