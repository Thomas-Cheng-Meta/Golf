# DAT Companion App Examples

Example code for integrating the `golf-distance-rbm` FastAPI server with a
Ray-Ban Meta Device Access Toolkit (DAT) companion app.

## Architecture

```
Ray-Ban Meta Glasses
        | (Bluetooth)
        v
DAT Companion App (phone)         <-- these examples
        | (HTTP POST / WebSocket)
        v
golf-distance-rbm Server          <-- python -m golf_distance_rbm.server
        |
  detect flag -> depth -> distance
        |
        v
JSON response -> Companion App -> Glasses speaker
```

## Examples

### Python Test Client (`python_client/`)

Standalone test client — great for verifying the server works before building
the mobile app.

```bash
# Start the server (separate terminal)
python -m golf_distance_rbm.server

# Test with a simulated image
cd examples/python_client
python test_client.py --simulate

# Test with a real golf photo
python test_client.py --image ../../test_golf.jpg

# Fast detection only (no depth)
python test_client.py --image photo.jpg --detect-only

# Base64 JSON endpoint
python test_client.py --simulate --base64

# Stream webcam frames via WebSocket
pip install websockets
python test_client.py --stream

# Point to a remote server
python test_client.py --simulate --server http://192.168.1.50:8000
```

### Android (Kotlin) — `android/GolfDistanceActivity.kt`

Minimal Android Activity showing the full DAT integration flow:

1. **Data classes** matching the API JSON response (`MeasureResponse`, `Detection`, `Distance`)
2. **DAT SDK stubs** for camera capture (replace `TODO`s with real DAT SDK calls)
3. **OkHttp** multipart POST to `/api/measure`
4. **Result handling** with confidence-based voice phrasing
5. **Glasses speaker** playback via DAT audio API (stubbed)

**Dependencies** (add to `app/build.gradle`):
```gradle
implementation "com.meta.wearables:dat-sdk:0.4.0"
implementation "com.squareup.okhttp3:okhttp:4.12.0"
implementation "org.jetbrains.kotlinx:kotlinx-coroutines-android:1.7.3"
implementation "com.google.code.gson:gson:2.10.1"
```

**Key integration points to customize:**
- `SERVER_URL` — set to your server's IP (same WiFi as phone)
- `initializeDATConnection()` — replace with real DAT SDK init
- `captureAndMeasure()` — replace with real DAT camera capture
- `announceViaGlasses()` — replace with real DAT audio playback

### iOS (Swift) — `ios/GolfDistanceViewController.swift`

Minimal UIKit ViewController showing the full DAT integration flow:

1. **Codable structs** matching the API JSON response
2. **GolfDistanceAPIClient** class with URLSession multipart POST
3. **DAT SDK stubs** for camera capture (replace `TODO`s with real DAT SDK calls)
4. **Programmatic UI** — large distance label, confidence, measure button
5. **AVSpeechSynthesizer** fallback for local TTS testing

**Dependencies** (add via Swift Package Manager):
```swift
.package(url: "https://github.com/facebook/meta-wearables-dat-ios", from: "0.4.0")
```

**Key integration points to customize:**
- `serverURL` in `GolfDistanceAPIClient` init
- `captureFrameFromGlasses()` — replace with real DAT camera capture
- `announceViaGlasses()` — replace with real DAT audio playback

## Server Setup

Before running any companion app, start the backend:

```bash
# Install server dependencies
cd golf-distance-rbm
python -m pip install -e ".[server]"

# Start on all interfaces (so phone can reach it)
python -m golf_distance_rbm.server --host 0.0.0.0 --port 8000

# Verify from phone browser:
# http://<your-pc-ip>:8000/docs
```

## DAT SDK Setup

1. Join: https://fb.workplace.com/groups/wearablesdevplatfeedback/
2. Meta AI app v246+ on phone
3. Glasses firmware: "Supernova Release Stable"
4. Enable Developer Mode: Meta AI app → Settings → App Info → tap build number 5x
5. SDK repos:
   - Android: https://github.com/facebook/meta-wearables-dat-android
   - iOS: https://github.com/facebook/meta-wearables-dat-ios
6. Docs: https://wearables.developer.meta.com/docs/develop/
