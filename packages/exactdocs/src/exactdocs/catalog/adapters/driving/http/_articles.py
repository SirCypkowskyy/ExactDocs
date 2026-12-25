"""The routes that read a version's articles, their tags and their earlier paths."""

from typing import Annotated

from fastapi import APIRouter, Query

from exactdocs.catalog.dtos import (
    Article,
    ArticleList,
    ArticleSort,
    GetArticleQuery,
    Limit,
    ListArticlesQuery,
    ListTagsQuery,
    Offset,
    RenameAnswer,
    RenameDirection,
    ResolveRenamedPathQuery,
    TagFilter,
    TagList,
)
from exactdocs.catalog.models import TagMatch
from exactdocs.catalog.ports.driving import (
    GetArticle,
    ListArticles,
    ListTags,
    ResolveRenamedPath,
)
from exactdocs_kernel import DEFAULT_LIMIT, MAX_NAME, MAX_PATH, MAX_TAG_LENGTH, MAX_TAGS


def articles_router(
    *,
    list_articles: ListArticles,
    list_tags: ListTags,
    get_article: GetArticle,
    resolve_renamed_path: ResolveRenamedPath,
) -> APIRouter:
    """Build the routes that read the articles of a version.

    Args:
        list_articles: Lists a version's articles.
        list_tags: Lists a version's tags.
        get_article: Reads one article.
        resolve_renamed_path: Follows a path across a version's renames.

    Returns:
        The router.
    """
    router = APIRouter()  # untagged: OpenAPI would list the tag of the router above twice

    # Both article routes take the ref as `?ref=` (it may contain `/`); no ref means the
    # default version. They come after `/versions/{ref:path}` and cannot be mistaken for it.
    @router.get("/{owner}/{repo}/articles")
    async def list_version_articles(
        owner: str,
        repo: str,
        ref: str | None = None,
        path_prefix: Annotated[
            str,
            Query(
                description=(
                    "Only paths inside this directory: `guide` matches `guide/install.md`, "
                    "not `guide-old/x.md`. Empty lists everything."
                )
            ),
        ] = "",
        tags: Annotated[
            list[Annotated[str, Query(max_length=MAX_TAGS * (MAX_TAG_LENGTH + 1))]] | None,
            Query(
                max_length=MAX_TAGS,
                description=(
                    "Only articles with these tags: comma-separated, or repeat the parameter. "
                    "Case does not matter."
                ),
            ),
        ] = None,
        tags_match: Annotated[
            TagMatch, Query(description="`any` (default): one of the tags; `all`: every tag.")
        ] = TagMatch.ANY,
        q: Annotated[
            str | None,
            Query(
                max_length=MAX_NAME,
                description="Only articles whose path or title contains this text (any case).",
            ),
        ] = None,
        sort: Annotated[
            ArticleSort | None,
            Query(
                description=(
                    "The sort field; prefix `-` for descending. Default: `path`. An unknown "
                    "field is a 422."
                ),
            ),
        ] = None,
        limit: Limit = DEFAULT_LIMIT,
        cursor: str | None = None,
        offset: Annotated[
            Offset | None,
            Query(
                description=(
                    "Jump to a page: skip this many matches, in the order and with the filters "
                    "of the cursor walk. Not with `cursor`; the page's `next_cursor` goes on "
                    "from it."
                )
            ),
        ] = None,
    ) -> ArticleList:
        """List a version's articles (no ref: the default version), sorted by path.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            ref: Exact imported ref; none: the default version.
            path_prefix: Only paths inside this directory.
            tags: Only articles with these tags.
            tags_match: `any` or `all` of the tags.
            q: Text the path or title contains.
            sort: The sort field, `-` for descending.
            limit: How many articles per page.
            cursor: The previous page's `next_cursor`.
            offset: How many matches to skip instead of a cursor.

        Returns:
            The page, with its next cursor.
        """
        query = ListArticlesQuery(
            library=f"/{owner}/{repo}",
            ref=ref,
            path_prefix=path_prefix,
            tag_filter=TagFilter(
                tags=[t for value in tags or [] for t in value.split(",") if t.strip()],
                match=tags_match,
            ),
            q=q,
            sort=sort,
            limit=limit,
            cursor=cursor,
            offset=offset,
        )
        return await list_articles(query)

    @router.get("/{owner}/{repo}/tags")
    async def list_version_tags(owner: str, repo: str, ref: str | None = None) -> TagList:
        """List the most used tags of a version's articles (no ref: the default version).

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            ref: Exact imported ref; none: the default version.

        Returns:
            The tags with their counts.
        """
        return await list_tags(ListTagsQuery(library=f"/{owner}/{repo}", ref=ref))

    @router.get("/{owner}/{repo}/article")
    async def get_one_article(
        owner: str,
        repo: str,
        path: Annotated[str, Query(min_length=1, max_length=MAX_PATH)],
        ref: str | None = None,
    ) -> Article:
        """Read one article of a version (no ref: the default version), verbatim as imported.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            path: The article's path in the repository.
            ref: Exact imported ref; none: the default version.

        Returns:
            The article with its metadata.
        """
        return await get_article(GetArticleQuery(library=f"/{owner}/{repo}", ref=ref, path=path))

    @router.get("/{owner}/{repo}/renamed-path")
    async def get_renamed_path(
        owner: str,
        repo: str,
        path: Annotated[
            str,
            Query(
                min_length=1,
                max_length=MAX_PATH,
                description=(
                    "With `from`: the article's path in `from`. Otherwise `forward`: its path in "
                    "the version imported before `ref`; `back`: its path in `ref`."
                ),
            ),
        ],
        ref: str | None = None,
        direction: Annotated[
            RenameDirection,
            Query(
                description=(
                    "`forward` (default): old to new path; `back`: new to old. Ignored with `from`."
                )
            ),
        ] = RenameDirection.FORWARD,
        from_ref: Annotated[
            str | None,
            Query(
                alias="from",
                description=(
                    "The exact imported ref `path` is from: the renames of every version between "
                    "it and `ref` are followed, either way. None: one hop by `direction`."
                ),
            ),
        ] = None,
    ) -> RenameAnswer:
        """Follow `path` across the renames git saw when versions were imported.

        With `from`, `path` is from that version, and the rename maps between it and `ref` are
        followed hop by hop (older to newer or back): `new_path` is its path in `ref`. Versions
        with no import link between them (another branch, a version removed in between) give
        `null`. Without `from`, one hop across the renames git saw when `ref` was imported.

        `renamed` is `null` when it was not moved (or no renames are known). An unknown library
        or version, or a version without an active manifest, is a 404 instead.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository.
            path: The path to follow.
            ref: Exact imported ref; none: the default version.
            direction: `forward` or `back`.
            from_ref: The version `path` is from; none: one hop by `direction`.

        Returns:
            The move, or `null` in `renamed`.
        """
        found = await resolve_renamed_path(
            ResolveRenamedPathQuery(
                library=f"/{owner}/{repo}",
                ref=ref,
                path=path,
                direction=direction,
                from_ref=from_ref,
            )
        )
        return RenameAnswer(renamed=found)

    return router
