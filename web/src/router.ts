/** Hash routes of the app (pure). Unknown or malformed hashes fall back to the home screen. */

export type Route =
  | { readonly name: "profiles" }
  | { readonly name: "home" }
  | { readonly name: "lesson" }
  | { readonly name: "history" }
  | { readonly name: "roadmap" }
  | { readonly name: "badges" }
  | { readonly name: "notebook" }
  | { readonly name: "settings" }
  | { readonly name: "wallet" }
  | { readonly name: "admin" }
  | { readonly name: "lessonDetail"; readonly id: string };

export type RouteName = Route["name"];

const ID = /^[A-Za-z0-9_-]{1,64}$/;

export function parseRoute(hash: string): Route {
  const [head = "", arg = ""] = hash.replace(/^#\/?/, "").split("/");
  switch (head) {
    case "profiles":
      return { name: "profiles" };
    case "lesson":
      return { name: "lesson" };
    case "roadmap":
      return { name: "roadmap" };
    case "badges":
      return { name: "badges" };
    case "notebook":
      return { name: "notebook" };
    case "settings":
      return { name: "settings" };
    case "wallet":
      return { name: "wallet" };
    case "admin":
      return { name: "admin" };
    case "history":
      return arg && ID.test(arg) ? { name: "lessonDetail", id: arg } : { name: "history" };
    default:
      return { name: "home" };
  }
}

export function routeHref(route: Route): string {
  switch (route.name) {
    case "profiles":
      return "#/profiles";
    case "lesson":
      return "#/lesson";
    case "history":
      return "#/history";
    case "roadmap":
      return "#/roadmap";
    case "badges":
      return "#/badges";
    case "notebook":
      return "#/notebook";
    case "settings":
      return "#/settings";
    case "wallet":
      return "#/wallet";
    case "admin":
      return "#/admin";
    case "lessonDetail":
      return `#/history/${route.id}`;
    case "home":
      return "#/home";
  }
}
