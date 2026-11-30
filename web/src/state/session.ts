/** Which learner is using the app on this browser. Storage can be unavailable: then nobody is. */

const KEY = "emma.profile.v1";
const ID = /^[A-Za-z0-9_-]{1,64}$/;

export function loadProfileId(storage: Storage | null): string | null {
  try {
    const raw = storage?.getItem(KEY) ?? null;
    return raw && ID.test(raw) ? raw : null;
  } catch {
    return null;
  }
}

export function saveProfileId(storage: Storage | null, id: string | null): void {
  try {
    if (id === null) storage?.removeItem(KEY);
    else storage?.setItem(KEY, id);
  } catch {
    // private mode / blocked storage: the choice just won't persist
  }
}
