/** Who is signed in on this page (filled once from `GET /api/me`). */
import { LOCAL_ME, type Me } from "../api/account-schema";

type Listener = (me: Me) => void;

let current: Me = LOCAL_ME;
const listeners = new Set<Listener>();

export function account(): Me {
  return current;
}

export function setAccount(me: Me): void {
  current = me;
  for (const listener of listeners) listener(me);
}

export function onAccount(listener: Listener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** "Tài khoản: …" for the profile picker and the menu; null on this Mac (nobody signs in). */
export function accountLine(me: Me): string | null {
  return me.email ? `Tài khoản: ${me.email}` : null;
}
