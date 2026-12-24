"""AsciiDoc articles (#752): each construct, written as the Markdown the chunker takes."""

import time
from collections.abc import Mapping
from textwrap import dedent

import pytest

from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.constants import (
    ARTICLE_SUFFIXES,
    ASCIIDOC_SUFFIXES,
    MAX_INCLUDE_DEPTH,
    MAX_MARKUP_REASON,
)
from exactdocs.ingestion.constants._asciidoc import _ATTRIBUTE_ITEM
from exactdocs.ingestion.errors import NoArticlesError
from exactdocs.ingestion.models import (
    ConvertedArticle,
    IncludeRefused,
    PathSelection,
    converted_article,
    needs_conversion,
)

PAGE = "docs/guides/server.adoc"


class Files:
    """A fake ``IncludedFiles``: the given files, everything else refused; records what is read."""

    def __init__(self, files: Mapping[str, str] | None = None) -> None:
        self.files = dict(files or {})
        self.asked: list[str] = []

    def read(self, path: str) -> str | IncludeRefused:
        self.asked.append(path)
        if path in self.files:
            return self.files[path]
        return IncludeRefused(reason="not among the imported files")


def convert(
    source: str, files: Mapping[str, str] | None = None, path: str = PAGE
) -> ConvertedArticle:
    return AsciiDocConverter().convert(path, dedent(source).lstrip("\n"), Files(files))


def body(source: str, files: Mapping[str, str] | None = None, path: str = PAGE) -> str:
    return convert(source, files, path).body


# --- which files are AsciiDoc ---


def test_adoc_and_asciidoc_files_are_articles_converted_first() -> None:
    assert set(ASCIIDOC_SUFFIXES) <= set(ARTICLE_SUFFIXES)
    assert AsciiDocConverter().suffixes == (".adoc", ".asciidoc")
    assert needs_conversion("docs/a.adoc")
    assert needs_conversion("docs/B.ASCIIDOC")
    assert needs_conversion("docs/a.rst")
    assert not needs_conversion("docs/a.md")
    selection = PathSelection.of([])
    assert selection.selects("docs/guides/server.adoc")
    assert selection.selects("docs/other.asciidoc")


def test_the_no_articles_message_names_every_format_read() -> None:
    message = str(NoArticlesError())
    for suffix in (".md", ".mdx", ".rst", ".adoc", ".asciidoc"):
        assert suffix in message
    assert ".txt" not in message  # only when a path names it


# --- sections ---


def test_section_titles_become_headings_by_level_and_the_header_is_dropped() -> None:
    text = body(
        """
        = Server Guide
        Jane Doe <jane@example.com>
        v1.0, 2024-01-01
        :toc: left

        Intro.

        == Configuring

        === TLS

        ==== Ciphers

        ## Markdown style
        """
    )
    assert text == (
        "# Server Guide\n\nIntro.\n\n## Configuring\n\n### TLS\n\n#### Ciphers\n\n"
        "## Markdown style\n"
    )


def test_section_titles_cut_the_chunks_and_make_the_outline() -> None:
    converted = convert(
        """
        = Guide

        Opening.

        == Install

        Run the installer.

        == Configure

        Edit the file.
        """
    )
    chunks = MarkdownChunker().chunk(converted_article(PAGE, converted))
    assert [c.heading_path for c in chunks] == [
        ("Guide",),
        ("Guide", "Install"),
        ("Guide", "Configure"),
    ]
    assert converted_article(PAGE, converted).title == "Guide"


# --- attributes and conditionals ---


def test_attributes_are_substituted_and_undefined_ones_stay_as_written() -> None:
    text = body(
        """
        = Guide
        :project_name: Keycloak
        :version: 26.0
        :long: first \\
        second

        {project_name} {version} is here; {undefined} stays; \\{project_name} is escaped.
        {long}.{nbsp}{plus}
        """
    )
    assert "Keycloak 26.0 is here; {undefined} stays; {project_name} is escaped." in text
    assert "first second.\u00a0+" in text


def test_attributes_can_be_unset_and_redefined_in_document_order() -> None:
    text = body(
        """
        :name: one

        A {name}.

        :name: two

        B {name}.

        :name!:

        C {name}.
        """
    )
    assert text == "A one.\n\nB two.\n\nC {name}.\n"


def test_listing_blocks_keep_references_unless_they_ask_for_attributes() -> None:
    text = body(
        """
        :version: 26.0

        ----
        image: keycloak:{version}
        ----

        [source,yaml,subs="attributes+"]
        ----
        image: keycloak:{version}
        ----
        """
    )
    assert "```\nimage: keycloak:{version}\n```" in text
    assert "```yaml\nimage: keycloak:26.0\n```" in text


def test_conditionals_keep_or_drop_what_they_enclose() -> None:
    text = body(
        """
        :community: true
        :edition: 2

        ifdef::community[]
        Community.
        endif::[]

        ifdef::product[]
        Product.
        endif::[]

        ifndef::product[]
        Not product.
        endif::[]

        ifdef::community,product[Any of them.]

        ifdef::community+product[Both of them.]

        ifeval::[{community} == true]
        Evaluated.
        endif::[]

        ifeval::[{edition} > 10]
        Too high.
        endif::[]

        ifdef::product[]
        ifdef::community[]
        Nested.
        endif::[]
        endif::[]
        """
    )
    for kept in ("Community.", "Not product.", "Any of them.", "Evaluated."):
        assert kept in text
    for dropped in ("Product.\n", "Both of them.", "Too high.", "Nested."):
        assert dropped not in text


def test_comments_are_dropped() -> None:
    text = body(
        """
        Shown.
        // a line comment

        ////
        A comment block.
        ////

        [comment]
        Not shown either.

        Also shown.
        """
    )
    assert text == "Shown.\n\nAlso shown.\n"


# --- includes ---


def test_includes_are_read_relative_to_the_including_file() -> None:
    files = {
        "docs/guides/partials/intro.adoc": "== Intro\n\ninclude::../shared/note.adoc[]\n",
        "docs/guides/shared/note.adoc": "From {where}.\n",
    }
    text = body(
        """
        = Guide
        :where: the shared folder

        include::partials/intro.adoc[]
        """,
        files,
    )
    assert text == "# Guide\n\n## Intro\n\nFrom the shared folder.\n"


def test_absolute_include_starts_at_the_repository_root() -> None:
    files = {"x.adoc": "Root.\n", "docs/guides/x.adoc": "Local.\n"}
    assert body("include::/x.adoc[]\n", files) == "Root.\n"


def test_an_include_target_may_name_attributes() -> None:
    files = {"docs/guides/topics/a.adoc": "Topic A.\n"}
    text = body(":topics: topics\n\ninclude::{topics}/a.adoc[]\n", files)
    assert text == "Topic A.\n"


def test_an_include_that_cannot_be_read_is_named_in_the_article_and_its_problems() -> None:
    converted = convert("Before.\n\ninclude::missing.adoc[]\n\ninclude::gone.adoc[opts=optional]\n")
    assert "Not included: missing.adoc (not among the imported files)." in converted.body
    assert "gone.adoc" not in converted.body
    assert converted.problems == (
        "AsciiDoc: include docs/guides/missing.adoc: not among the imported files",
    )


def test_an_include_in_a_comment_block_is_not_read() -> None:
    files = Files({"docs/guides/secret.adoc": "Leaked.\n"})
    source = "Shown.\n\n////\ninclude::secret.adoc[]\n////\n"
    converted = AsciiDocConverter().convert(PAGE, source, files)
    assert converted.body == "Shown.\n"
    assert files.asked == []


def test_an_include_in_a_listing_that_cannot_be_read_says_so_in_the_code() -> None:
    converted = convert("[source,java]\n----\ninclude::Missing.java[]\n----\n")
    assert converted.body == (
        "```java\nNot included: Missing.java (not among the imported files).\n```\n"
    )


def test_includes_never_leave_the_repository_or_loop() -> None:
    files = {"docs/guides/self.adoc": "Again.\n\ninclude::self.adoc[]\n"}
    converted = convert(
        "include::../../../etc/passwd[]\n\ninclude::https://example.com/x.adoc[]\n\n"
        "include::self.adoc[]\n",
        files,
    )
    assert "Again." in converted.body
    (problem,) = converted.problems
    assert "not a path inside the repository" in problem
    assert "it includes itself" in problem


def test_includes_nest_at_most_the_include_depth() -> None:
    files = {
        f"docs/guides/{n}.adoc": f"Level {n}.\n\ninclude::{n + 1}.adoc[]\n"
        for n in range(MAX_INCLUDE_DEPTH + 2)
    }
    converted = convert("include::0.adoc[]\n", files)
    assert f"Level {MAX_INCLUDE_DEPTH - 1}." in converted.body
    assert f"Level {MAX_INCLUDE_DEPTH + 1}." not in converted.body
    assert f"more than {MAX_INCLUDE_DEPTH} levels deep" in converted.problems[0]


def test_an_include_takes_its_lines_and_tags() -> None:
    files = {
        "docs/guides/Main.java": (
            "package x;\n"
            "// tag::start[]\n"
            "class Main {\n"
            "  // tag::body[]\n"
            "  void run() {}\n"
            "  // end::body[]\n"
            "}\n"
            "// end::start[]\n"
        )
    }
    text = body(
        """
        [source,java]
        ----
        include::Main.java[tags=body]
        ----

        [source,java]
        ----
        include::Main.java[tag=start;!body]
        ----

        ----
        include::Main.java[lines=1;3..3]
        ----

        ----
        include::Main.java[]
        ----
        """,
        files,
    )
    blocks = text.split("\n\n")
    assert blocks[0] == "```java\n  void run() {}\n```"
    assert blocks[1] == "```java\nclass Main {\n}\n```"
    assert blocks[2] == "```\npackage x;\nclass Main {\n```"
    assert "tag::" not in blocks[3]
    assert "void run() {}" in blocks[3]


def test_tag_wildcards_select_tagged_or_untagged_lines() -> None:
    files = {
        "docs/guides/t.txt": (
            "u1\n// tag::x[]\nt1\n// end::x[]\n// tag::y[]\nt2\n// end::y[]\nu2\n"
        )
    }

    def lines(tags: str) -> str:
        return body(f"----\ninclude::t.txt[tags={tags}]\n----\n", files)

    assert lines("!*") == "```\nu1\nu2\n```\n"  # only what is outside tags
    assert lines("*;!y") == "```\nt1\n```\n"  # tagged regions, not y, nothing untagged
    assert lines("**;!y") == "```\nu1\nt1\nu2\n```\n"
    assert lines("!y") == "```\nu1\nt1\nu2\n```\n"


def test_an_include_moves_its_section_titles_by_the_level_offset() -> None:
    files = {"docs/guides/chapter.adoc": "= Chapter\n\n== Part\n"}
    text = body("= Book\n\ninclude::chapter.adoc[leveloffset=+1]\n\n== After\n", files)
    assert text == "# Book\n\n## Chapter\n\n### Part\n\n## After\n"


def test_an_included_file_inside_a_listing_is_code() -> None:
    files = {"docs/guides/conf.adoc": "== Not a heading\n:not: an attribute\n// kept\n"}
    text = body("----\ninclude::conf.adoc[]\n----\n", files)
    assert text == "```\n== Not a heading\n:not: an attribute\n// kept\n```\n"


# --- blocks ---


def test_code_blocks_keep_their_language() -> None:
    text = body(
        """
        :source-language: bash

        [source,java]
        ----
        class A {}
        ----

        [,python]
        ----
        print(1)
        ----

        [source]
        ----
        kc.sh start
        ----

        ....
        literal text
        ....

        ```json
        {"a": 1}
        ```

        [source,xml]
        <a/>

          indented literal
          paragraph
        """
    )
    for block in (
        "```java\nclass A {}\n```",
        "```python\nprint(1)\n```",
        "```bash\nkc.sh start\n```",
        "```\nliteral text\n```",
        '```json\n{"a": 1}\n```',
        "```xml\n<a/>\n```",
        "```\nindented literal\nparagraph\n```",
    ):
        assert block in text, block


def test_a_code_block_title_comes_before_it_and_callouts_become_a_list() -> None:
    text = body(
        """
        .Starting the server
        [source,bash]
        ----
        kc.sh start <1>
        ----
        <1> Starts it.
        <2> Second.
        """
    )
    assert text == (
        "**Starting the server**\n\n```bash\nkc.sh start <1>\n```\n\n1. Starts it.\n2. Second.\n"
    )


def test_admonitions_become_alerts() -> None:
    text = body(
        """
        NOTE: A note
        on two lines.

        [WARNING]
        Be careful.

        .Read this
        [IMPORTANT]
        ====
        First.

        Second.
        ====

        [TIP]
        --
        Open block tip.
        --

        CAUTION: Hot.
        """
    )
    assert text == (
        "> [!NOTE]\n> A note on two lines.\n\n"
        "> [!WARNING]\n> Be careful.\n\n"
        "> [!IMPORTANT]\n> **Read this**: First.\n>\n> Second.\n\n"
        "> [!TIP]\n> Open block tip.\n\n"
        "> [!CAUTION]\n> Hot.\n"
    )


def test_example_sidebar_and_open_blocks_show_their_content() -> None:
    text = body(
        """
        .An example
        ====
        Inside the example.
        ====

        ****
        A sidebar.
        ****

        --
        An open block.
        --
        """
    )
    assert text == "**An example**\n\nInside the example.\n\nA sidebar.\n\nAn open block.\n"


def test_quote_and_verse_blocks_become_markdown_quotes() -> None:
    text = body(
        """
        [quote, Ada Lovelace, Notes]
        ____
        The engine weaves patterns.
        ____

        [verse, A Poet]
        ____
        Line one
        Line two
        ____
        """
    )
    assert "> The engine weaves patterns.\n>\n> — Ada Lovelace, Notes" in text
    assert "> Line one\\\n> Line two\n>\n> — A Poet" in text


def test_breaks_images_and_the_table_of_contents() -> None:
    text = body(
        """
        :imagesdir: ../images

        Before.

        '''

        <<<

        toc::[]

        .The architecture
        image::arch/diagram.png[Architecture, 600]

        image::https://example.com/logo.svg[]

        An inline image:icons/ok.png[OK] here.
        """
    )
    assert text == (
        "Before.\n\n* * *\n\n**The architecture**\n\n![Architecture](../images/arch/diagram.png)"
        "\n\n![logo](https://example.com/logo.svg)"
        "\n\nAn inline ![OK](../images/icons/ok.png) here.\n"
    )


def test_a_passthrough_block_is_shown_as_code() -> None:
    text = body("++++\n<div>raw</div>\n++++\n\n[stem]\n++++\nx^2\n++++\n")
    assert text == "```html\n<div>raw</div>\n```\n\n```math\nx^2\n```\n"


# --- lists ---


def test_lists_nest_by_marker() -> None:
    text = body(
        """
        * one
        ** one a
        *** one a i
        * two
        - dash
        """
    )
    assert text == "- one\n  - one a\n    - one a i\n- two\n  - dash\n"


def test_ordered_and_check_lists() -> None:
    text = body(
        """
        . first
        . second
        .. second a

        * [x] done
        * [ ] to do
        """
    )
    assert text == "1. first\n2. second\n   1. second a\n\n- [x] done\n- [ ] to do\n"


def test_a_list_item_continues_on_the_next_lines_and_takes_attached_blocks() -> None:
    text = body(
        """
        . Install it
        from the archive.
        +
        [source,bash]
        ----
        tar xf kc.tar.gz
        ----
        +
        Then start it.
        . Done.
        """
    )
    assert text == (
        "1. Install it from the archive.\n\n   ```bash\n   tar xf kc.tar.gz\n   ```\n\n"
        "   Then start it.\n\n2. Done.\n"
    )


def test_description_lists() -> None:
    text = body(
        """
        CPU:: The brain.
        RAM::
        The memory.
        Disk;; Storage.
        """
    )
    assert text == "- **CPU**: The brain.\n- **RAM**: The memory.\n  - **Disk**: Storage.\n"


def test_two_lists_with_other_markers_after_a_blank_line_stay_apart() -> None:
    assert body("* a\n\n. b\n") == "- a\n\n1. b\n"


# --- tables ---


def test_a_table_becomes_a_pipe_table() -> None:
    text = body(
        """
        .Options
        [cols="1,2",options="header"]
        |===
        |Name |Description

        |`port`
        |The *port* \\| number.

        |host
        |The host.
        |===
        """
    )
    assert text == (
        "**Options**\n\n| Name | Description |\n| --- | --- |\n"
        "| `port` | The **port** \\| number. |\n| host | The host. |\n"
    )


def test_table_cells_span_and_repeat() -> None:
    text = body(
        """
        [cols="3*"]
        |===
        |a |b |c
        2+|wide |d
        .2+|tall |e |f
        |g |h
        3*|x
        |===
        """
    )
    assert text == (
        "| a | b | c |\n| --- | --- | --- |\n| wide |  | d |\n| tall | e | f |\n"
        "|  | g | h |\n| x | x | x |\n"
    )


def test_cells_in_asciidoc_style_and_literal_style() -> None:
    text = body(
        """
        |===
        |Kind |Value

        a|* one
        * two
        l|raw *text*
        |===
        """
    )
    assert "| - one - two | `raw *text*` |" in text


def test_csv_and_dsv_tables() -> None:
    text = body(
        """
        ,===
        Name,Value
        "a, b",1
        ,===

        :===
        k:v
        :===
        """
    )
    assert "| Name | Value |\n| --- | --- |\n| a, b | 1 |" in text
    assert "| k | v |\n| --- | --- |" in text


def test_a_table_may_name_any_separator() -> None:
    text = body(
        """
        [separator=¦]
        |===
        ¦a|b ¦c
        ¦d ¦e
        |===
        """
    )
    assert text == "| a\\|b | c |\n| --- | --- |\n| d | e |\n"


# --- inline markup ---


def test_inline_formatting() -> None:
    text = body(
        "*bold* and **un**constrained, _italic_ and __it__alic, `code`, `+{raw}*+`,"
        ' "`curved`", #marked#, +*not bold*+, a\\*b*, snake_case_name, C++ and x^2^.\n'
    )
    assert text == (
        "**bold** and **un**constrained, *italic* and *it*alic, `code`, `{raw}*`, "
        "“curved”, marked, \\*not bold\\*, a\\*b\\*, snake_case_name, C++ and x^2^.\n"
    )


def test_hard_line_breaks() -> None:
    assert body("One +\ntwo +\nthree\n") == "One\\\ntwo\\\nthree\n"


def test_links() -> None:
    text = body(
        "See https://keycloak.org[the site^], https://example.com/docs.\n"
        "link:../reference/api.adoc[the API] and link:https://x.org[X, window=_blank]\n"
        "and mailto:team@example.com[mail us] and https://example.com/a(b).\n"
    )
    assert text == (
        "See [the site](https://keycloak.org), <https://example.com/docs>. "
        "[the API](../reference/api.adoc) and [X](https://x.org) and "
        "[mail us](mailto:team@example.com) and <https://example.com/a(b>).\n"
    )


def test_cross_references_link_sections_and_other_files() -> None:
    text = body(
        """
        = Guide

        See <<_configuring_tls>>, <<tls,the TLS part>>, <<later>> and <<nowhere>>.
        Also xref:other.adoc#setup[the setup], <<../ref/api.adoc#,API>> and <<other#x>>.

        [[tls]]
        == Configuring TLS

        [#later]
        == Later on
        """
    )
    assert (
        "See [Configuring TLS](#configuring-tls), [the TLS part](#configuring-tls), "
        "[Later on](#later-on) and nowhere. Also [the setup](other.adoc), "
        "[API](../ref/api.adoc) and [x](other.adoc)."
    ) in text


def test_macros_footnotes_anchors_and_index_terms() -> None:
    text = body(
        "Press kbd:[Ctrl+C], click btn:[Save], use menu:File[Export > PDF].footnote:[A note.]"
        " [[here]]((Visible)) (((hidden, term)))end.\n"
    )
    assert text == (
        "Press `Ctrl+C`, click **Save**, use **File > Export > PDF**. (A note.) Visible end.\n"
    )


def test_text_that_markdown_would_read_as_markup_is_escaped() -> None:
    assert body("> not a quote in AsciiDoc\n") == "\\> not a quote in AsciiDoc\n"
    assert body("Some <b>tag</b> & [brackets].\n") == "Some \\<b>tag\\</b> & \\[brackets\\].\n"


# --- robustness ---


def test_unclosed_blocks_and_odd_input_never_raise() -> None:
    for source in (
        "----\nnever closed\n",
        "|===\n|a |b\n",
        "ifdef::x[]\nunclosed\n",
        "endif::[]\n",
        "[[]]\n[\n.\n* \n::\n",
        "\x00\x01\x02 {} {{}} <<>> xref:[]",
        "",
    ):
        converted = convert(source)
        assert isinstance(converted.body, str)


def test_attributes_that_multiply_each_other_stop_growing() -> None:
    lines = [":a0: xxxxxxxxxx"]
    lines += [f":a{n + 1}: " + f"{{a{n}}}" * 10 for n in range(7)]  # 10**8 characters
    converted = convert("\n".join(lines) + "\n\n{a7}\n")
    assert len(converted.body) < 4 * 2**20
    assert "{a" in converted.body  # past the budget references stay as written
    assert "attribute references" in converted.problems[0]


@pytest.mark.parametrize(
    ("source", "said"),
    [
        (f"[[s]]\n== {'x' * 5000}\n\n" + "<<s>> " * 1000, "cross references"),
        (f":imagesdir: {'x' * 5000}\n\n" + "image::a.png[]\n\n" * 1000, "image folders"),
    ],
)
def test_text_repeated_from_one_place_stops_at_the_budget(source: str, said: str) -> None:
    converted = convert(source)
    assert len(converted.body) < 2.2 * 2**20
    assert f"{said} past" in converted.problems[0]


def test_a_cross_reference_past_the_budget_shows_its_id() -> None:
    converted = convert(f"[[s]]\n== {'x' * 5000}\n\n" + "<<s>> " * 1000 + "\n\nsee <<s>>\n")
    assert converted.body.endswith("\n\nsee s\n")


def test_an_image_past_the_budget_shows_its_text() -> None:
    images = "image::a.png[]\n\n" * 1000
    converted = convert(f":imagesdir: {'x' * 5000}\n\n{images}image::a.png[Diagram]\n")
    assert converted.body.endswith("\n\nDiagram\n")


def test_a_code_language_too_long_to_be_one_is_dropped() -> None:
    assert body(f":source-language: {'x' * 5000}\n\n[source]\n----\na\n----\n") == "```\na\n```\n"


def test_huge_table_spans_and_repeats_are_cut_to_the_table() -> None:
    text = body("|===\n|a |b\n.1000000000+|x |y\n1000000000.1000000000+|z\n100000000*|w\n|===\n")
    assert text.startswith("| a | b |\n| --- | --- |\n| x | y |\n")
    assert len(text) < 2000


def test_a_table_wider_than_the_limit_is_kept_as_text() -> None:
    for source in (
        '[cols="100000000*"]\n|===\n|a\n|===\n',
        "|===\n" + "|c" * 1000 + "\n|===\n",
        ",===\n" + "a," * 1000 + "\n" + "b\n" * 1000 + ",===\n",
    ):
        converted = convert(source)
        assert converted.body.startswith("```asciidoc\n")
        assert len(converted.body) < 2 * len(source) + 100
        assert "table wider than" in converted.problems[0]


def test_a_cols_count_in_other_digits_does_not_break_the_article() -> None:
    converted = convert('[cols="²"]\n|===\n|a |b\n|===\n')
    assert converted.body.startswith("| a |")  # a table, not the article as plain text
    assert converted.problems == ()


def test_an_include_indent_is_bounded_and_only_takes_digits() -> None:
    files = {"docs/guides/a.txt": "x\n"}
    huge = body("----\ninclude::a.txt[indent=1000000000]\n----\n", files)
    assert huge == "```\n" + " " * 16 + "x\n```\n"
    odd = convert("== Title\n\n----\ninclude::a.txt[indent=²]\n----\n", files)
    assert odd.body.startswith("## Title")
    assert odd.problems == ()


def test_deeply_nested_blocks_are_kept_as_text() -> None:
    depth = 40
    source = "".join(f"{'=' * (4 + n)}\n" for n in range(depth)) + "deep\n"
    source += "".join(f"{'=' * (4 + n)}\n" for n in reversed(range(depth)))
    converted = convert(source)
    assert "deep" in converted.body
    assert "nested more than" in converted.problems[0]


def test_a_long_problem_is_cut() -> None:
    source = "".join(f"include::missing-{n:03}-{'x' * 40}.adoc[]\n\n" for n in range(40))
    (problem,) = convert(source).problems
    assert len(problem) == MAX_MARKUP_REASON
    assert problem.endswith("…")


def test_the_version_names_the_converter() -> None:
    assert AsciiDocConverter().version.startswith("asciidoc ")


@pytest.mark.parametrize(
    ("text", "items"),
    [
        ("source,java", ["source", "java"]),
        ('source,yaml,subs="attributes+"', ["source", "yaml", 'subs="attributes+"']),
        ('cols="1,2",options="header"', ['cols="1,2"', 'options="header"']),
        ("quote,'Mark Twain, Jr.',Speech", ["quote", "'Mark Twain, Jr.'", "Speech"]),
        ("alt=\"a 'b', c\",width=10", ["alt=\"a 'b', c\"", "width=10"]),
        ('"unclosed, still one', ['"unclosed, still one']),
        ('a "b, c" d,e', ['a "b, c" d', "e"]),
        ("", [""]),
        (",,", ["", "", ""]),
    ],
)
def test_attribute_lists_split_at_commas_outside_quotes(text: str, items: list[str]) -> None:
    assert _ATTRIBUTE_ITEM.findall(text + ",") == items


def test_quotes_without_a_closing_comma_cannot_stall_the_attribute_split() -> None:
    started = time.perf_counter()
    for quote in "\"'":
        assert _ATTRIBUTE_ITEM.search(quote + ("!" + quote) * 18) is None
    assert time.perf_counter() - started < 0.1


@pytest.mark.parametrize(
    "source",
    [
        *(
            "= T\n\n" + opening * 20_000 + "\n"
            for opening in (
                *("(((", "((", "http://a[", "link:a[", "kbd:[", "footnote:[", "image:a["),
                *(
                    "xref:a[",
                    "xref:",
                    "xref:a<<",
                    "image:a",
                    "kbd:",
                    "<<a, ",
                    "pass:[",
                    "[[a,",
                    "[a",
                    '"`a',
                    "+++a ",
                ),
                *("`a ", "``a", "*a ", "_a ", "#a ", "+a "),
            )
        ),
        "= T\n\nhttp://a" + "." * 40_000 + "x\n",
        "= a" + " " * 40_000 + "b\n",
        "ifeval::[a" + " " * 40_000 + "b]\nx\nendif::[]\n",
    ],
    ids=lambda source: source[5:14].strip() or "spaces",
)
def test_markup_that_never_closes_is_read_in_linear_time(source: str) -> None:
    started = time.process_time()
    article = convert(source)

    assert time.process_time() - started < 5
    assert not article.problems


@pytest.mark.parametrize(
    ("source", "written"),
    [
        ("(((hidden))) a ((shown)) b", "a shown b"),
        ("a (()))", "a )"),
        ("*a* then *b", "**a** then \\*b"),
        ("`a` then `b", "`a` then \\`b"),
        (
            "http://a.example/x[X] and http://b.example/y[",
            "[X](http://a.example/x) and <http://b.example/y>\\[",
        ),
        ("see http://a.example/x...", "see <http://a.example/x>..."),
        ("kbd:[A] kbd:[B", "`A` kbd:\\[B"),
        ("[.role]#x# y# #z", "x# y #z"),
        ("image:a image:b[c]", "image:a ![c](b)"),
        ("xref:a<<b,c>>", "xref:ac"),
    ],
)
def test_markup_closes_at_its_own_mark_and_an_open_one_stays_text(
    source: str, written: str
) -> None:
    assert body(source + "\n").rstrip("\n") == written


@pytest.mark.parametrize(
    ("source", "written"),
    [
        ("image:{}[x]", "![x]({})"),
        ("xref:{}.adoc[x]", "[x]({}.adoc)"),
        ("footnote:{}[x]", " (x)"),
    ],
)
def test_a_target_may_have_any_length(source: str, written: str) -> None:
    target = "data:image/svg+xml;base64," + "A" * 5_000

    assert body(source.format(target) + "\n").strip() == written.format(target).strip()
