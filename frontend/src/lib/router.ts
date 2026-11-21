import { useEffect, useState } from "react";

export type Route = "/" | "/signin" | "/new" | "/giveaway" | "/history";
const ROUTES: Route[] = ["/", "/signin", "/new", "/giveaway", "/history"];

function current(): Route {
  const path = window.location.hash.replace(/^#/, "") || "/";
  return (ROUTES as string[]).includes(path) ? (path as Route) : "/";
}

/** Minimal hash router: enough for 5 views, no extra dependency to audit. */
export function useRoute(): Route {
  const [route, setRoute] = useState<Route>(current);
  useEffect(() => {
    const onChange = () => setRoute(current());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export function navigate(route: Route): void {
  window.location.hash = route;
}
