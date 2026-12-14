#!/bin/sh
# Builds YNK-Studio.apk on Ubuntu with the apt Android tools.
set -e
cd "$(dirname "$0")"
J=/usr/lib/android-sdk/platforms/android-23/android.jar
rm -rf build && mkdir -p build/obj
cp -r assets build/assets
cp ../assets/outro.mp4 build/assets/
# Third-party files are fetched at build time and kept in dl/, not in the repository.
mkdir -p dl build/assets/fonts
pack() { [ -f "dl/$2" ] || (cd dl && npm pack --silent "$1" >/dev/null); mkdir -p "build/pk/$2" && tar xzf "dl/$2" -C "build/pk/$2"; }
pack vosk-browser@0.0.8 vosk-browser-0.0.8.tgz
cp build/pk/vosk-browser-0.0.8.tgz/package/dist/vosk.js build/assets/
for f in mukta:5.3.1:800 baloo-2:5.3.1:800 rozha-one:5.3.1:400; do
  IFS=: read -r name ver weight <<END
$f
END
  pack "@fontsource/$name@$ver" "fontsource-$name-$ver.tgz"
  for set in devanagari latin; do cp "build/pk/fontsource-$name-$ver.tgz/package/files/$name-$set-$weight-normal.woff2" build/assets/fonts/; done
done
# Offline Hindi speech model (about 40 MB, Apache 2.0) used to time the captions.
M=vosk-model-small-hi-0.22
if [ -z "$SKIP_MODEL" ]; then
  [ -f dl/$M.zip ] || { curl -fL --retry 3 -o dl/$M.tmp "https://alphacephei.com/vosk/models/$M.zip" && mv dl/$M.tmp dl/$M.zip; }
  sha256sum dl/$M.zip
  unzip -q dl/$M.zip -d build/model
  tar czf build/assets/model.bin -C build/model $M
fi
javac --release 8 -cp "$J" -d build/obj src/in/ynk/studio/Main.java
dalvik-exchange --dex --min-sdk-version=26 --output=build/classes.dex build/obj
aapt package -f -0 bin -M AndroidManifest.xml -S res -A build/assets -I "$J" -F build/u.apk
(cd build && zip -q u.apk classes.dex && zipalign -f 4 u.apk a.apk)
# A fixed key (GitHub secret KEYSTORE_B64) lets a new build install over the old one.
if [ -n "$KEYSTORE_B64" ]; then echo "$KEYSTORE_B64" | base64 -d > build/key.jks
elif [ -f key.jks ]; then cp key.jks build/key.jks
else keytool -genkeypair -keystore build/key.jks -storepass android -keypass android -alias k -keyalg RSA -keysize 2048 -validity 10000 -dname CN=YNK
fi
apksigner sign --ks build/key.jks --ks-pass pass:android --out build/YNK-Studio.apk build/a.apk
apksigner verify build/YNK-Studio.apk
