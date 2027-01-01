import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { appPlaceQueryOptions } from "../api/app-place";
import { PLACE_DEBOUNCE_MS } from "../constants";
import type { AppPlace } from "../model/add-library";
import { ownerAndName } from "../model/add-library";
import { appAddress } from "../model/connect-app";

/** Which app reads the typed repository, as far as GitHub has said. */
interface Placed {
  /** Undefined until GitHub said, or when it can't be asked. */
  place: AppPlace | undefined;
  asking: boolean;
}

/**
 * Asks GitHub, while `wanted`, which of the instance's apps is installed on the repository of an
 * address: once typing rests, and again whenever the person comes back from GitHub.
 * `library`: the one that comes from the address already.
 */
export function useAppPlace(rawUrl: string, wanted: boolean, library?: string): Placed {
  const url = rawUrl.trim();
  const [settled, setSettled] = useState(url);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(url), PLACE_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [url]);
  const whole = wanted && ownerAndName(appAddress(url)) !== undefined;
  const { data, isError } = useQuery({
    ...appPlaceQueryOptions(settled, library),
    enabled: whole && settled === url,
  });
  const place = whole && settled === url ? data : undefined;
  return { place, asking: whole && !place && !(isError && settled === url) };
}

/** Runs `then` in the render that first knows the app is installed; it may set state. */
export function useWhenInstalled(place: AppPlace | undefined, then: () => void) {
  const installed = place?.installed === true;
  const [was, setWas] = useState(installed);
  if (installed === was) return;
  setWas(installed);
  if (installed) then();
}
