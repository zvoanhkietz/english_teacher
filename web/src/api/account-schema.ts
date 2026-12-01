/** Who is signed in (the email of the Cloudflare login), from `GET /api/me`. */
import { z } from "zod";

export const meSchema = z.object({
  email: z.string().nullable().catch(null).default(null),
  local: z.boolean().catch(false).default(false),
  logoutUrl: z.string().nullable().catch(null).default(null),
  isAdmin: z.boolean().catch(false).default(false),
});

export type Me = z.infer<typeof meSchema>;

/** On this Mac, with no login (also what an older server that has no /api/me means). */
export const LOCAL_ME: Me = { email: null, local: true, logoutUrl: null, isAdmin: false };

export const SESSION_EXPIRED = "Phiên đăng nhập đã hết hạn — tải lại trang để đăng nhập lại.";

/** Only a same-site path may be followed for logging out (never a link the server could forge
 *  to another site). */
export function safeLogoutUrl(url: string | null): string | null {
  if (!url?.startsWith("/") || url.startsWith("//")) return null;
  return url;
}
