import { Link, useNavigate } from "@tanstack/react-router";
import { ChevronDown } from "lucide-react";
import { formatNumber, useLanguage, useMessages } from "@/shared/lib/i18n";
import { cn } from "@/shared/lib/utils";
import { Button } from "@/shared/ui/button";
import { LibraryCombobox } from "@/shared/ui/library-combobox";
import { LibraryMark } from "@/shared/ui/library-mark";
import { facetChip, VISIBLE_FACETS } from "../../constants";
import { messages } from "../../messages";
import { type GlobalResults, splitLibrary } from "../../model/global";

/* The libraries a search over all of them can be narrowed to. */

const chipTone = (selected: boolean) =>
  selected
    ? "bg-route text-route-foreground"
    : "bg-secondary text-secondary-foreground can-hover:hover:bg-accent";

/** `owner/repo` with the owner softer and the repo firm; the owner gives way first when it is long. */
function LibraryName({ id }: { id: string }) {
  const { owner, repo } = splitLibrary(id);
  return (
    <span className="flex min-w-0 items-baseline">
      <span className="min-w-0 shrink truncate opacity-70">{owner}/</span>
      <span className="max-w-full shrink-0 truncate font-medium">{repo}</span>
    </span>
  );
}

function FacetLink({
  f,
  q,
  library,
}: {
  f: GlobalResults["libraries"][number];
  q: string;
  library?: string;
}) {
  const t = useMessages(messages);
  const language = useLanguage();
  const selected = library === f.library;
  return (
    <li className="max-w-full min-w-0 lg:w-full">
      <Link
        to="/search"
        search={{ q, library: f.library }}
        title={f.library}
        aria-label={t.facets.library(f.library, f.matches)}
        aria-current={selected ? "page" : undefined}
        className={cn(facetChip, chipTone(selected))}
      >
        <span className="flex min-w-0 items-center gap-2">
          <LibraryMark id={f.library} size="sm" />
          <LibraryName id={f.library} />
        </span>
        <span aria-hidden="true" className="shrink-0 tabular-nums opacity-80">
          {formatNumber(f.matches, language)}
        </span>
      </Link>
    </li>
  );
}

/** Libraries with matches: chips above the hits on a phone, a column beside them from `lg`. */
export function Facets({ data, q, library }: { data: GlobalResults; q: string; library?: string }) {
  const t = useMessages(messages);
  const language = useLanguage();
  const navigate = useNavigate();
  const total = data.libraries.reduce((sum, f) => sum + f.matches, 0);
  const shown = data.libraries.filter((f, i) => i < VISIBLE_FACETS || f.library === library);
  const shownIds = new Set(shown.map((f) => f.library));
  const rest = data.libraries.filter((f) => !shownIds.has(f.library));
  return (
    <nav aria-label={t.facets.label} data-tour="search-facets" className="space-y-2">
      <ul className="flex flex-wrap gap-x-2 gap-y-2 lg:flex-col lg:gap-y-1">
        <li className="lg:w-full">
          <Link
            to="/search"
            search={{ q }}
            aria-label={t.facets.allLabel(total)}
            aria-current={library ? undefined : "page"}
            className={cn(facetChip, chipTone(!library))}
          >
            <span>{t.facets.all}</span>
            <span aria-hidden="true" className="tabular-nums opacity-80">
              {formatNumber(total, language)}
            </span>
          </Link>
        </li>
        {shown.map((f) => (
          <FacetLink key={f.library} f={f} q={q} {...(library && { library })} />
        ))}
      </ul>
      {rest.length > 0 && (
        // The rest of the libraries with matches, in the library combobox: typed to, not scrolled.
        <LibraryCombobox
          label={t.facets.label}
          options={rest.map((f) => ({
            id: f.library,
            detail: formatNumber(f.matches, language),
            detailLabel: t.facets.matches(f.matches),
          }))}
          value={undefined}
          onChange={(id) => id && void navigate({ to: "/search", search: { q, library: id } })}
        >
          <Button
            variant="ghost"
            size="sm"
            className="px-1 font-normal text-muted-foreground can-hover:hover:text-foreground lg:min-h-9"
          >
            {t.facets.more(rest.length)}
            <ChevronDown aria-hidden="true" />
          </Button>
        </LibraryCombobox>
      )}
    </nav>
  );
}
