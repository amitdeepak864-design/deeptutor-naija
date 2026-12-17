# NaijaTutor AI — Android, iOS and Windows apps

## Why thin clients

The original DeepTutor desktop app (`apps/desktop`) bundles the **entire**
backend and runs it on the user's machine. That cannot work for a paid service:
each install would have its own accounts, its own Premium flags and its own
limits, and a student could edit them. NaijaTutor therefore uses **one hosted
server**, and the apps are secure windows onto it:

| Platform | Project | Technology | Loads |
|---|---|---|---|
| Android (APK/AAB) | `apps/mobile/android` | Capacitor 9 | `https://<your-domain>/naija` |
| iOS | `apps/mobile/ios` | Capacitor 9 | same |
| Windows | `apps/windows` | Electron 45 + electron-builder (NSIS installer) | same |

Benefits: Premium bought anywhere works everywhere; all limits are enforced by
the server; a web update reaches every app at once, with no app-store review.

The apps identify themselves to the server (`X-NaijaTutor-Platform` and a
`NaijaTutorApp/<platform>` user-agent suffix), which is how the iOS app hides
purchasing (see below). The `apps/desktop` local-runtime app is left untouched
for people who want a private, offline DeepTutor.

## Android

Requirements: Node 24+ (the Capacitor 9 CLI requires it), JDK 21, Android SDK
(platform 37 and build-tools) — easiest via Android Studio.

These exact steps were run successfully on Linux (debug APK, unsigned release APK
and AAB). The built app was not run on a device.

```bash
cd apps/mobile && npm install
```

```bash
NAIJATUTOR_APP_URL=https://naijatutor.example.ng npx cap sync android
```

Debug APK (installable for testing):

```bash
cd apps/mobile/android && ./gradlew assembleDebug
```

Release builds need a signing key. Create one once and keep it safe — losing it
means you can never update the app on Play:

```bash
keytool -genkeypair -v -keystore naijatutor-release.jks -alias naijatutor -keyalg RSA -keysize 2048 -validity 10000
```

Then create `apps/mobile/android/keystore.properties` (git-ignored):

```properties
storeFile=/absolute/path/naijatutor-release.jks
storePassword=...
keyAlias=naijatutor
keyPassword=...
```

```bash
cd apps/mobile/android && ./gradlew bundleRelease
```

```bash
cd apps/mobile/android && ./gradlew assembleRelease
```

Outputs: `app/build/outputs/bundle/release/app-release.aab` (upload to Play
Console) and `app/build/outputs/apk/release/app-release.apk` (direct install).

Notes:
- App id `ng.naijatutor.app` (change with `NAIJATUTOR_APP_ID` before the first `cap sync`; it cannot change after publishing).
- The Android back button goes back in the web history and exits on the first screen (Capacitor default).
- Paystack checkout opens inside the app; bank-app/USSD links hand off to the phone.
- If the server cannot be reached, the bundled `www/offline.html` page shows a **Try again** button.
- Icons and splash screens: `python apps/mobile/scripts/make_icons.py` regenerates the green "NT" mark. Replace with designed artwork any time.
- Google Play's payments policy: Play generally requires Google Play Billing for digital goods sold *inside* an app. Before publishing on Play, check Google's current Payments policy and its programmes for your region. If an external Paystack checkout is not allowed for your listing, set the Android build to hide purchasing the same way as iOS (platform `android` in `PURCHASE_BLOCKED_PLATFORMS` in `deeptutor/api/routers/naijatutor.py`) and let students upgrade on the website.

## iOS

Requirements: a Mac with Xcode 16+, an Apple Developer account. iOS apps
**cannot be built on Linux or Windows.**

```bash
cd apps/mobile && npm install && NAIJATUTOR_APP_URL=https://naijatutor.example.ng npx cap sync ios
```

```bash
npx cap open ios
```

In Xcode, set your Team and bundle id, then Product → Archive.

### Apple's rules on payments (read before submitting)

Apple's App Review Guideline **3.1.1** says digital content and features that are
unlocked inside an app must be sold with **In-App Purchase**. Exceptions such as
the US-storefront external purchase link entitlement and the "reader app" rule
do not cover a paid study app sold in Nigeria. So the iOS build:

- **never shows a purchase button, price-based upgrade prompt, or Paystack link**
  (`purchase_allowed` is `false` for platform `ios`, and the checkout API refuses
  requests from the iOS app with 403);
- lets students who already bought Premium (on the website or Android) **sign in
  and use it** — this is allowed for content bought elsewhere (guideline 3.1.3(b), multiplatform services);
- does not tell users to go and buy elsewhere.

Apple may still ask for In-App Purchase during review. If you want to sell inside
the iOS app, you will need to add StoreKit IAP and server-side receipt
validation; that is not part of this release. Check Apple's current guidelines
before each submission — they change.

## Windows

```bash
cd apps/windows && npm install
```

Point the app at your server in `apps/windows/app-config.json` (`appUrl`), then:

```bash
npm run dist:win
```

Output: `apps/windows/dist/NaijaTutor AI Setup 1.0.0.exe` (NSIS installer, per-user,
desktop + Start-menu shortcuts). Building on Linux needs Wine for the NSIS
uninstaller step; building on Windows needs nothing extra.

Security: Node integration off, sandboxed renderer, context isolation; only the
NaijaTutor origin and Paystack checkout load inside the window, everything else
opens in the default browser; `javascript:`/`file:` navigations are blocked.
`npm test` runs the navigation-policy tests.

The installer is **unsigned**. Windows SmartScreen will warn users until you sign
it with a code-signing certificate (set `win.signAndEditExecutable: true` and
configure `CSC_LINK`/`CSC_KEY_PASSWORD` per electron-builder's documentation).
