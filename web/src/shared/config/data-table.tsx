import {
  Ban,
  CircleCheck,
  CircleSlash,
  CircleX,
  Clock,
  LoaderCircle,
  TriangleAlert,
  Unplug,
} from "lucide-react";
import type { ReactNode } from "react";
import { pill, pillTone } from "@/shared/config/recipes";
import { cn } from "@/shared/lib/utils";
import type { StateLook } from "@/shared/ui/data-table/cells";
import type { SkeletonShape } from "@/shared/ui/data-table/columns";
import type { ServerSource } from "@/shared/ui/data-table/server-pages";
import type { PageSize } from "@/shared/ui/data-table/table-search";
import { Skeleton } from "@/shared/ui/skeleton";

export const libraryLink =
  "rounded underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring";

/** Job and sync states as pill tones and icons (the icon spins while running). */
export const STATE_LOOKS: Readonly<Record<string, StateLook>> = {
  queued: { tone: "neutral", icon: Clock },
  running: { tone: "route", icon: LoaderCircle, spin: true },
  succeeded: { tone: "positive", icon: CircleCheck },
  failed: { tone: "destructive", icon: CircleX },
  cancelled: { tone: "neutral", icon: Ban },
  no_access: { tone: "warning", icon: Unplug },
  skipped: { tone: "neutral", icon: CircleSlash },
  warning: { tone: "warning", icon: TriangleAlert },
};

export const CHIP_LOOKS = {
  mono: "rounded-sm bg-accent px-1.5 py-0.5 font-mono text-small text-foreground",
  pill: cn(pill, pillTone.neutral),
} as const;

export const pageBlockedLook =
  "aria-disabled:cursor-not-allowed aria-disabled:bg-transparent aria-disabled:opacity-40";

export const pageNumberLook = "num w-auto min-w-11 px-2 fine:min-w-8";

/** The API's largest page (`exactdocs_kernel.MAX_LIMIT`): a picker asks for one such page. */
export const MAX_LIMIT = 200;

/** The API's largest `offset` (`exactdocs_kernel.MAX_OFFSET`): farther pages walk by cursor. */
export const MAX_OFFSET = 10_000;

export const SKELETON_SHAPES: Record<SkeletonShape, ReactNode> = {
  text: <Skeleton className="h-4 w-4/5 max-w-48" />,
  mono: <Skeleton className="h-4 w-28" />,
  pill: <Skeleton className="h-5 w-16 rounded-full" />,
  avatar: (
    <span className="flex items-center gap-2">
      <Skeleton className="size-6 flex-none rounded-full" />
      <Skeleton className="h-4 w-24" />
    </span>
  ),
  number: <Skeleton className="ml-auto h-4 w-10" />,
  meter: (
    <span className="flex flex-col gap-1.5">
      <Skeleton className="h-1.5 w-28 rounded-full" />
      <Skeleton className="h-3 w-20" />
    </span>
  ),
};

export const PAGE_SIZES = [5, 20, 50, 100] as const;

export const DEFAULT_PAGE_SIZE: PageSize = 20;

export const PAGE_SIZES_STORAGE_KEY = "exactdocs-table-sizes";

/** Stands in for the source in client mode (the query is disabled). */
export const NO_SOURCE: ServerSource<never> = {
  key: ["data-table", "no-source"],
  fetchPage: () => Promise.reject(new Error("no source")),
};

export const READY_QUERY = { isPending: false, isError: false, refetch: () => {} } as const;
