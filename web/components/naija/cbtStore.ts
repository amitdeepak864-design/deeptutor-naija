import { browserStorage } from "@/shared/storage";

/**
 * Local backup of an in-progress CBT attempt, so a dropped connection or a
 * closed tab never loses answers. The server copy is the source of truth; the
 * local copy holds edits not yet acknowledged by the server.
 */
export interface LocalAttempt {
  answers: Record<string, string | null>;
  flags: number[];
  current_index: number;
  dirty: boolean;
  updated_at: number;
}

const key = (id: string) => `naijatutor:cbt:${id}`;

export function readLocal(id: string): LocalAttempt | null {
  try {
    const raw = browserStorage.readRaw("local", key(id));
    return raw ? (JSON.parse(raw) as LocalAttempt) : null;
  } catch {
    return null;
  }
}

export function writeLocal(id: string, value: LocalAttempt): void {
  try {
    browserStorage.writeRaw("local", key(id), JSON.stringify(value));
  } catch {
    // storage full or disabled: the server save still runs
  }
}

export function clearLocal(id: string): void {
  try {
    browserStorage.removeRaw("local", key(id));
  } catch {
    /* ignore */
  }
}
