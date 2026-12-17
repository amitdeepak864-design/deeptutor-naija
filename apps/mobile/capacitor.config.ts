import type { CapacitorConfig } from "@capacitor/cli";

/**
 * NaijaTutor AI mobile shell.
 *
 * The app loads the hosted NaijaTutor web app (one server, one account
 * database), so Premium bought on any device works everywhere and every limit
 * is enforced on the server. Set NAIJATUTOR_APP_URL to your public https URL
 * before `npx cap sync`.
 */
const appUrl = process.env.NAIJATUTOR_APP_URL || "https://naijatutor.example.ng";
const host = new URL(appUrl).host;

const config: CapacitorConfig = {
  appId: process.env.NAIJATUTOR_APP_ID || "ng.naijatutor.app",
  appName: "NaijaTutor AI",
  // Shown only when the server cannot be reached (offline page with Retry).
  webDir: "www",
  server: {
    url: `${appUrl.replace(/\/$/, "")}/naija`,
    cleartext: false,
    errorPath: "offline.html",
    // Paystack's hosted checkout opens inside the app on Android; the iOS
    // build never starts a purchase (see docs/naijatutor/MOBILE_AND_DESKTOP.md).
    allowNavigation: [host, "checkout.paystack.com", "standard.paystack.co", "paystack.com"],
  },
  android: {
    appendUserAgent: "NaijaTutorApp/android",
    allowMixedContent: false,
  },
  ios: {
    appendUserAgent: "NaijaTutorApp/ios",
    contentInset: "automatic",
    limitsNavigationsToAppBoundDomains: false,
  },
  plugins: {
    SplashScreen: {
      launchShowDuration: 1200,
      backgroundColor: "#0b7a3e",
      showSpinner: false,
    },
    StatusBar: {
      backgroundColor: "#0b7a3e",
      style: "DARK",
    },
  },
};

export default config;
