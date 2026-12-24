import { Skeleton } from "@/shared/ui/skeleton";

export function ProvidersSkeleton({ label, rows }: { label: string; rows: number }) {
  return (
    <div aria-busy="true" className="max-w-2xl rounded-lg border border-border">
      <p role="status" className="sr-only">
        {label}
      </p>
      {Array.from({ length: rows }, (_, i) => (
        // biome-ignore lint/suspicious/noArrayIndexKey: placeholder rows have nothing else
        <div key={i} className="flex items-center gap-4 border-border px-4 py-3 not-first:border-t">
          <Skeleton className="size-5" />
          <div className="flex-1">
            <Skeleton className="h-4 w-28" />
            <Skeleton className="mt-1.5 h-3.5 w-40" />
          </div>
          <Skeleton className="h-8 w-28" />
        </div>
      ))}
    </div>
  );
}
