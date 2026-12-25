import type { LibraryDetail, Version } from "../../model/browse";

export interface ArticleViewProps {
  owner: string;
  repo: string;
  library: LibraryDetail;
  version: Version;
  path: string;
  tags: string | undefined;
}
