# Releasing btBRIDGE

1. Bump the version in `btbridge/__init__.py` and `sender_android/app/build.gradle` (`versionName`, and `versionCode` + 1).
2. Android: never use the file made by the **Run** button (it is flagged test-only and others get "app could not be installed").
   Android Studio -> open `sender_android` -> **Build -> Generate Signed App Bundle / APK -> APK -> release**.
   Keep the keystore (`.jks`) and its passwords **outside** the repo and backed up. You cannot update the app without it.
3. Mac + checksums: `tools/make_release.sh /path/to/app-release.apk` -> files appear in `dist/`.
4. Test the downloads like a stranger: install the APK on a phone that never had the debug build, unzip the Mac zip in a new
   folder on another Mac or user account, right-click `Install btBRIDGE.command` -> Open.
5. GitHub -> Releases -> **Draft a new release** -> tag `vX.Y.Z` -> paste `RELEASE_NOTES.md` -> attach everything in `dist/` -> Publish.
