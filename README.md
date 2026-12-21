# Zigo Download (Android)

Releases of the Zigo Download phone app. The app checks
`releases/latest/download/update.json` by itself and installs new versions.

Each release holds `update.json` (version and SHA-256 of each APK) and one APK per processor type
(`arm64-v8a`, `armeabi-v7a`). The phone installs an APK only if its checksum matches and it is signed
with the same key as the installed app.
