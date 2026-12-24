import { useEffect, useRef, useState } from "react";
import { SPINNER_DELAY_MS, SPINNER_MIN_MS } from "@/shared/config/ui";

/**
 * Whether to show a spinner for `loading`: only after half a second, so a fast answer never
 * flashes one, and for at least 200 ms once shown, so it never blinks.
 */
export function useDelayedLoading(loading: boolean): boolean {
  const [shown, setShown] = useState(false);
  const since = useRef(0);
  useEffect(() => {
    if (loading === shown) return;
    const wait = loading ? SPINNER_DELAY_MS : since.current + SPINNER_MIN_MS - Date.now();
    const timer = setTimeout(() => {
      since.current = Date.now();
      setShown(loading);
    }, wait);
    return () => clearTimeout(timer);
  }, [loading, shown]);
  return shown;
}
