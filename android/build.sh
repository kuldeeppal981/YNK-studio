#!/bin/sh
# Builds YNK-Studio.apk on Ubuntu with the apt Android tools.
set -e
cd "$(dirname "$0")"
J=/usr/lib/android-sdk/platforms/android-23/android.jar
rm -rf build && mkdir -p build/obj
javac --release 8 -cp "$J" -d build/obj src/in/ynk/studio/Main.java
dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/obj
aapt package -f -M AndroidManifest.xml -S res -A assets -I "$J" -F build/u.apk
(cd build && zip -q u.apk classes.dex && zipalign -f 4 u.apk a.apk)
keytool -genkeypair -keystore build/key.jks -storepass android -keypass android -alias k -keyalg RSA -keysize 2048 -validity 10000 -dname CN=YNK
apksigner sign --ks build/key.jks --ks-pass pass:android --out build/YNK-Studio.apk build/a.apk
apksigner verify build/YNK-Studio.apk
