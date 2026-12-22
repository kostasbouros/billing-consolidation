import { useEffect, useState } from "react";

/** The page address after "#", e.g. "/admin/users". No router library: the hash is enough for
 * a handful of screens and needs no server-side fallback. */
export function useHash(): string {
  const [hash, setHash] = useState(() => window.location.hash.replace(/^#/, ""));
  useEffect(() => {
    const changed = () => setHash(window.location.hash.replace(/^#/, ""));
    window.addEventListener("hashchange", changed);
    return () => window.removeEventListener("hashchange", changed);
  }, []);
  return hash;
}
