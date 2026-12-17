# Testing report

This file records what was actually run on 17 December 2026 in a Linux
container, and what was not. Nothing here claims more than that.

## Tested and passing

| What | How | Result |
|---|---|---|
| NaijaTutor backend | `pytest tests/naijatutor` (36 tests: signup and device/IP limits, quotas, AI-question charge hook, Premium grant/revoke with audit, Paystack verify and webhook checks for amount, currency, reference, status, signature, duplicates, CBT attempts, autosave, timer, marking, demo locks, question import, lessons, exam calendar, settings) | 36 passed |
| Existing DeepTutor backend | full `pytest tests --ignore=tests/integration` | 15,658 passed. 17 failed, and the same 17 also fail on the unmodified earlier commit in this container (module install/rollback, CLI runtime lease, KB eval and data-volume tests that need packaging or network access). None of them involve NaijaTutor code |
| Web app | `npm run typecheck`, `eslint` (0 errors), `npm run test:node` (1543 tests), `npm run build` (production build) | all passed |
| Python style | `ruff format --check .` | clean. `ruff check .` shows 3 errors that were already in upstream DeepTutor files, none in NaijaTutor code |
| End-to-end, phone-sized browser | Local backend, web app and a **fake Paystack server**, driven by Playwright as a Pixel 7: signup, login, dashboard, CBT exam (answer, flag, save, go offline, reconnect, reload and resume, palette, submit confirmation, results, review), upgrade page, lessons, admin blocked for a student, admin tabs (overview, students, questions, payments, settings) | passed |
| Payment flow, end to end | Checkout, verify before paying (stays demo), "pay" on the fake server, verify (Premium granted, receipt NTR-2026-000001) | passed **against the fake server only** |
| Android build | Android SDK platform 37, JDK 21, Gradle 9.8.2: `npx cap sync android`, then `./gradlew assembleDebug assembleRelease bundleRelease` | **built**: `app-debug.apk` (4.7 MB), `app-release-unsigned.apk` and `app-release.aab` (unsigned, because no signing key exists yet). Checked with `aapt2`: app id `ng.naijatutor.app`, label "NaijaTutor AI", only the INTERNET permission, `allowBackup=false`, target SDK 37, no plain-HTTP traffic. **Not run** on a phone or emulator (none available here) |
| Windows app navigation rules | `npm test` in `apps/windows` | passed |

## Not tested, or only partly tested

- **Real Paystack.** paystack.com cannot be reached from the build container. The
  integration follows Paystack's documented API (initialize, verify, HMAC-SHA512
  webhook signature) and was tested against mocks and a local fake server. Run a
  test-mode payment with your own `sk_test_` key before going live; see
  SETUP_AND_DEPLOYMENT.md.
- **Real AI answers.** The question limit is tested at the turn-pipeline level. No
  language model was configured, so no real tutor answer was generated.
- **Android on a real device.** Install `app-debug.apk` on a phone after you have
  deployed the server, because the app loads your live site. Sign release builds with
  your own key (see MOBILE_AND_DESKTOP.md).
- **iOS.** It needs macOS and Xcode, which are not available here. The project is
  generated; purchase buttons are hidden in the iOS app (see MOBILE_AND_DESKTOP.md).
- **Windows installer.** The NSIS `.exe` installer needs Wine on Linux, and Wine
  crashed in this container. A portable zip (`electron-builder --win zip`) did
  build, but it could not be run here. Build the installer with the GitHub workflow
  (runs on `windows-latest`) or on a Windows PC.
- **Load and scale.** No load testing was done. Rate limits are kept in process,
  which is enough for a single server.
- **Legal text.** The terms and privacy notice are drafts with placeholders. A
  Nigerian lawyer should review them.
