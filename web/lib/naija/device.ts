import { browserStorage } from "@/shared/storage";

/**
 * NaijaTutor install identity and platform.
 *
 * The device id is a random value kept in localStorage. It is only a hint for
 * the server's anti-abuse counters (the server stores a salted hash); access
 * itself is always decided by the logged-in account. Clearing browser data
 * does not reset a student's daily allowance, because that is counted per
 * account on the server.
 */

const DEVICE_KEY = "naijatutor:device";

export type NaijaPlatform = "web" | "android" | "ios" | "windows";

function randomId(): string {
  const c = globalThis.crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  const bytes = new Uint8Array(16);
  if (c && typeof c.getRandomValues === "function") c.getRandomValues(bytes);
  else for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export function naijaDeviceId(): string {
  if (typeof window === "undefined") return "";
  try {
    let id = browserStorage.readRaw("local", DEVICE_KEY);
    if (!id || !/^[A-Za-z0-9-]{8,64}$/.test(id)) {
      id = randomId();
      browserStorage.writeRaw("local", DEVICE_KEY, id);
    }
    return id;
  } catch {
    return "";
  }
}

export function naijaPlatform(): NaijaPlatform {
  if (typeof window === "undefined") return "web";
  const w = window as unknown as {
    Capacitor?: { getPlatform?: () => string };
    naijatutorDesktop?: unknown;
  };
  const cap = w.Capacitor?.getPlatform?.();
  if (cap === "ios" || cap === "android") return cap;
  if (w.naijatutorDesktop) return "windows";
  const ua = window.navigator.userAgent || "";
  if (/NaijaTutorApp\/ios/i.test(ua)) return "ios";
  if (/NaijaTutorApp\/android/i.test(ua)) return "android";
  if (/NaijaTutorApp\/windows/i.test(ua)) return "windows";
  return "web";
}

export function naijaHeaders(): Record<string, string> {
  const headers: Record<string, string> = { "X-NaijaTutor-Platform": naijaPlatform() };
  const id = naijaDeviceId();
  if (id) headers["X-NaijaTutor-Device"] = id;
  return headers;
}

/** Append the device hint to a WebSocket URL (browsers cannot set WS headers). */
export function withNaijaDevice(url: string): string {
  const id = naijaDeviceId();
  if (!id) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}nt_device=${encodeURIComponent(id)}`;
}
