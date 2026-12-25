"""DocBook XML articles (#753): each construct, written as the Markdown the chunker takes."""

import re
import time
from textwrap import dedent

import pytest

from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.markup.docbook import DocBookConverter
from exactdocs.ingestion.adapters.driven.markup.docbook._index._scan import protected_spans
from exactdocs.ingestion.adapters.driven.markup.docbook._source import _only_declarations
from exactdocs.ingestion.constants import ARTICLE_SUFFIXES, CONVERTED_SUFFIXES, MAX_MARKUP_REASON
from exactdocs.ingestion.constants._markup import (
    _DOCBOOK_SUFFIXES,
    _MARKUP_NAMES,
    _MAX_ELEMENT_DEPTH,
    _MAX_ENTITY_DEPTH,
    _MAX_EXPANDED,
    _MAX_WRITTEN,
)
from exactdocs.ingestion.errors import NoArticlesError
from exactdocs.ingestion.models import (
    ConvertedArticle,
    IncludeRefused,
    NotThisMarkup,
    PathSelection,
    converted_article,
    needs_conversion,
)

PAGE = "doc/src/sgml/guards.sgml"


class Files:
    """A fake ``IncludedFiles`` that refuses everything and records what is asked."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def read(self, path: str) -> str | IncludeRefused:
        self.asked.append(path)
        return IncludeRefused(reason="not in the imported files")


def convert(source: str, path: str = PAGE) -> ConvertedArticle:
    result = DocBookConverter().convert(path, dedent(source).strip() + "\n", Files())
    assert isinstance(result, ConvertedArticle), result
    return result


def body(source: str) -> str:
    return convert(source).body


def skipped(source: str, path: str = PAGE) -> str:
    result = DocBookConverter().convert(path, dedent(source).strip() + "\n", Files())
    assert isinstance(result, NotThisMarkup), result
    return result.reason


def test_an_optional_part_keeps_its_brackets() -> None:
    written = body("""
        <sect1><title>T</title>
          <para><function>regexp_match</function>(<parameter>string</parameter>
          <type>text</type><optional
          >, <parameter>flags</parameter> <type>text</type></optional>)</para>
          <synopsis>regexp_match(string text<optional>, flags text</optional>)</synopsis>
          <para><literal>NULLS<optional> FIRST</optional></literal></para>
        </sect1>
    """)

    assert "`regexp_match`(`string` `text`\\[, `flags` `text`\\])" in written
    assert "```\nregexp_match(string text[, flags text])\n```" in written
    assert "`NULLS[ FIRST]`" in written


def test_a_command_synopsis_keeps_its_brackets_choices_and_repeats() -> None:
    written = body("""
        <refentry id="app-vacuumdb"><refnamediv><refname>vacuumdb</refname></refnamediv>
        <refsynopsisdiv><cmdsynopsis><command>vacuumdb</command
        ><arg rep="repeat"><replaceable>option</replaceable></arg
        ><group choice="plain"><arg choice="plain"><option>-a</option></arg
        ><arg choice="plain"><option>--all</option></arg></group><sbr/><arg choice="req"
        ><option>-t</option> <replaceable>table</replaceable></arg
        ><group><arg>-v</arg><arg choice="opt">-q</arg></group></cmdsynopsis></refsynopsisdiv>
        </refentry>
    """)

    assert "```\nvacuumdb [option...] -a | --all\n{-t table} [-v | [-q]]\n```" in written


def test_superscripts_keys_and_menus_keep_their_meaning() -> None:
    written = body("""
        <sect1><title>T</title>
          <para>2<superscript>32</superscript> rows, x<superscript>n+1</superscript>.</para>
          <para>Press <keycombo><keycap>Control</keycap><keycap>C</keycap></keycombo> or
          <keycombo action="seq"><keycap>Esc</keycap><keycap>x</keycap></keycombo>.</para>
          <para><menuchoice><guimenu>File</guimenu><guimenuitem>Open</guimenuitem></menuchoice></para>
        </sect1>
    """)

    assert "2^32 rows, x^(n+1)." in written
    assert "Press `Control+C` or `Esc x`." in written
    assert "File > Open" in written


def test_a_superscript_in_code_keeps_its_caret() -> None:
    written = body("""
        <sect1><title>T</title>
          <para><literal>2<superscript>32</superscript></literal></para>
          <programlisting>x<superscript>n+1</superscript></programlisting>
        </sect1>
    """)

    assert "`2^32`" in written
    assert "```\nx^(n+1)\n```" in written


def test_spaces_at_the_ends_of_inline_elements_stay_between_the_words() -> None:
    written = body("""
        <sect1><title>T</title>
          <para>Use<emphasis> this </emphasis>option, see<link linkend="x"> that </link>page.</para>
          <para>Press <keycombo>
              <keycap>A</keycap>
            </keycombo>, then <citerefentry>
              <refentrytitle>ls</refentrytitle>
            </citerefentry>.</para>
        </sect1>
    """)

    assert "Use *this* option, see that page." in written
    assert "Press `A`, then ls." in written


def test_the_converter_names_its_suffixes_and_version() -> None:
    converter = DocBookConverter()

    assert converter.suffixes == _DOCBOOK_SUFFIXES == (".sgml", ".xml")
    assert converter.version.startswith("docbook ")
    assert set(_DOCBOOK_SUFFIXES) <= set(ARTICLE_SUFFIXES)
    assert needs_conversion("doc/src/sgml/ddl.SGML")
    assert needs_conversion("doc/guide.xml")


def test_every_converted_suffix_names_its_markup() -> None:
    assert {f".{suffix}" for suffix in _MARKUP_NAMES} == set(CONVERTED_SUFFIXES)
    assert _MARKUP_NAMES["sgml"] == _MARKUP_NAMES["xml"] == "DocBook"


def test_sgml_files_are_articles_and_xml_files_only_when_a_path_names_xml() -> None:
    every = PathSelection.of()
    folder = PathSelection.of(["doc/src/sgml/**"])
    named = PathSelection.of(["doc/**/*.xml"])

    assert every.selects("doc/src/sgml/ddl.sgml")
    assert folder.selects("doc/src/sgml/ref/create_policy.sgml")
    assert not every.selects("pom.xml")
    assert not folder.selects("doc/src/sgml/stylesheet.xml")
    assert named.selects("doc/xml/guide.xml")
    assert not named.selects("doc/notes.txt")  # naming .xml does not take .txt
    assert not PathSelection.of(["doc/**/*.txt"]).selects("doc/guide.xml")


@pytest.mark.parametrize(
    ("pattern", "path", "selected"),
    [
        ("docs/*.{sgml,xml}", "docs/a.xml", True),
        ("docs/a.xml", "docs/a.xml", True),
        ("docs.xml/", "docs.xml/pom.xml", False),
        ("docs.xml", "docs.xml/pom.xml", False),
        ("docs.xml/**/*.xml", "docs.xml/a.xml", True),
        ("docs/*.???", "docs/a.xml", False),
        ("notes.txt/*", "notes.txt/a.txt", False),
        ("docs/*.{rst,txt}", "docs/a.txt", True),
    ],
)
def test_a_path_names_a_suffix_in_the_file_s_own_name(
    pattern: str, path: str, selected: bool
) -> None:
    assert PathSelection.of([pattern]).selects(path) is selected


def test_no_articles_names_sgml_and_not_the_suffixes_a_path_must_name() -> None:
    message = str(NoArticlesError())

    assert ".sgml" in message
    assert ".xml" not in message
    assert ".txt" not in message


def test_sections_become_headings_one_level_below_their_section() -> None:
    written = body("""
        <chapter id="guards">
          <title>Row Guards</title>
          <para>Intro.</para>
          <sect1 id="guards-on"><title>Turning Guards On</title>
            <para>One.</para>
            <sect2><title>Modes</title><para>Two.</para></sect2>
          </sect1>
          <section><title>Untitled Neighbour</title>
          <simplesect><para>Three.</para></simplesect></section>
        </chapter>
    """)

    assert written == dedent("""\
        # Row Guards

        Intro.

        ## Turning Guards On

        One.

        ### Modes

        Two.

        ## Untitled Neighbour

        Three.
    """)


def test_the_article_title_and_outline_come_from_the_headings() -> None:
    source = """
        <chapter><title>Row <literal>guards</literal></title>
          <sect1><title>Enabling</title><para>Turn them on.</para></sect1>
        </chapter>
    """
    article = converted_article(PAGE, convert(source))
    chunks = MarkdownChunker().chunk(article)

    assert article.title == "Row guards"
    assert [c.heading_path for c in chunks][-1] == ("Row guards", "Enabling")


def test_deep_sections_stop_at_the_sixth_level() -> None:
    nested = "".join(f"<section><title>L{n}</title>" for n in range(1, 9))
    written = body(f"<chapter><title>Top</title>{nested}<para>x</para>{'</section>' * 8}</chapter>")

    assert "###### L5" in written
    assert "###### L8" in written
    assert "####### " not in written


def test_a_reference_page_is_titled_by_its_entry_and_names_its_purpose() -> None:
    written = body("""
        <refentry id="sql-createguard">
          <refmeta><refentrytitle>CREATE GUARD</refentrytitle><manvolnum>7</manvolnum></refmeta>
          <refnamediv><refname>CREATE GUARD</refname>
          <refpurpose>define a guard</refpurpose></refnamediv>
          <refsynopsisdiv>
          <synopsis>CREATE GUARD <replaceable>name</replaceable></synopsis></refsynopsisdiv>
          <refsect1><title>Description</title><para>Text.</para></refsect1>
        </refentry>
    """)

    assert written.startswith("# CREATE GUARD\n\nCREATE GUARD — define a guard\n\n")
    assert "```\nCREATE GUARD name\n```" in written
    assert "## Description" in written
    assert "manvolnum" not in written
    assert "\n7\n" not in written


def test_program_listings_keep_their_text_exactly() -> None:
    written = body("""
        <sect1><title>Code</title>
        <para>Run:
        <programlisting language="sql">
        SELECT 1 &lt; 2 &amp;&amp; <replaceable>x</replaceable>;
          -- indented <indexterm><primary>no</primary></indexterm>kept
        </programlisting>
        </para>
        <screen><![CDATA[$ psql &copy; <b>]]></screen>
        </sect1>
    """)

    assert "Run:\n\n```sql\nSELECT 1 < 2 && x;\n  -- indented kept\n```" in written
    assert "```\n$ psql &copy; <b>\n```" in written  # CDATA: no entity, no markup


def test_a_listing_keeps_the_spaces_that_end_its_last_line() -> None:
    written = body("<sect1><title>T</title><programlisting>a  \nb  </programlisting></sect1>")

    assert "```\na  \nb  \n```" in written


def test_names_one_types_are_inline_code_and_emphasis_is_italic() -> None:
    written = body("""
        <sect1><title>T</title><para>
          Use <command>CREATE GUARD</command> on <structname>pg_guard</structname> with
          <literal>a`b</literal>; <emphasis>never</emphasis> <emphasis role="bold">ever</emphasis>
          set <replaceable>name</replaceable>. A <firstterm>guard</firstterm> *is* [here].
        </para></sect1>
    """)

    assert "Use `CREATE GUARD` on `pg_guard` with ``a`b``;" in written
    assert "*never* **ever** set *name*." in written
    assert "A *guard* \\*is\\* \\[here\\]." in written


def test_a_para_that_holds_blocks_is_cut_around_them() -> None:
    written = body("""
        <sect1><title>T</title>
          <para>Before
            <itemizedlist><listitem><para>one</para></listitem><listitem><para>two</para></listitem></itemizedlist>
          after.</para>
        </sect1>
    """)

    assert "Before\n\n- one\n- two\n\nafter." in written


def test_lists_procedures_and_lists_of_terms() -> None:
    written = body("""
        <sect1><title>T</title>
          <orderedlist startingnumber="3">
          <listitem><para>c</para></listitem>
          <listitem><para>d</para><para>more</para></listitem></orderedlist>
          <procedure><title>Set up</title>
          <step><para>Install.</para></step><step><para>Run.</para></step></procedure>
          <variablelist>
            <varlistentry><term><varname>guard_mode</varname> (<type>enum</type>)</term>
              <listitem><para>How guards act.</para>
              <para>Default <literal>strict</literal>.</para></listitem>
            </varlistentry>
          </variablelist>
          <simplelist><member>x</member><member>y</member></simplelist>
        </sect1>
    """)

    assert "3. c\n\n4. d\n\n   more" in written
    assert "**Set up**\n\n1. Install.\n2. Run." in written
    expected = "- **`guard_mode` (`enum`)**: How guards act.\n\n  Default `strict`."
    assert expected in written
    assert "- x\n- y" in written


@pytest.mark.parametrize("start", ["\u00b2", "\u0663", "-2", "x"])
def test_a_starting_number_that_is_not_ascii_digits_starts_at_one(start: str) -> None:
    written = body(f"""
        <sect1><title>T</title>
          <orderedlist startingnumber="{start}"><listitem><para>a</para></listitem></orderedlist>
        </sect1>
    """)

    assert "1. a" in written


def test_a_step_s_title_and_a_list_s_introduction_are_kept() -> None:
    written = body("""
        <sect1><title>T</title>
          <procedure><title>Upgrade</title>
            <para>Do these in order.</para>
            <step><title>Stop the server</title><para>Run pg_ctl stop.</para></step>
            <step><para>Run pg_upgrade.</para></step>
          </procedure>
          <itemizedlist><para>Choose one:</para><listitem><para>a</para></listitem></itemizedlist>
        </sect1>
    """)

    assert "**Upgrade**: Do these in order.\n\n1. **Stop the server**: Run pg_ctl stop." in written
    assert "2. Run pg_upgrade." in written
    assert "Choose one:\n\n- a" in written


def test_admonitions_become_alerts_with_their_title() -> None:
    written = body("""
        <sect1><title>T</title>
          <warning><title>Careful</title><para>Owners bypass guards.</para></warning>
          <tip><para>One.</para><para>Two.</para></tip>
        </sect1>
    """)

    assert "> [!WARNING]\n> **Careful**: Owners bypass guards." in written
    assert "> [!TIP]\n> One.\n>\n> Two." in written


def test_tables_become_pipe_tables_with_a_header() -> None:
    written = body("""
        <sect1><title>T</title>
          <table><title>Modes</title><tgroup cols="2">
            <thead><row><entry>Mode</entry><entry>Effect</entry></row></thead>
            <tbody>
              <row><entry><literal>strict</literal></entry>
              <entry><para>Hide a|b.</para></entry></row>
              <row><entry>audit</entry></row>
            </tbody>
          </tgroup></table>
          <informaltable><tgroup cols="1">
          <tbody><row><entry>only</entry></row><row><entry>rows</entry></row></tbody></tgroup></informaltable>
        </sect1>
    """)

    assert (
        "**Modes**\n\n| Mode | Effect |\n| --- | --- |\n| `strict` | Hide a\\|b. |\n| audit |  |"
        in written
    )
    assert "| only |\n| --- |\n| rows |" in written


def test_cross_references_link_sections_of_the_file_and_show_other_ids() -> None:
    written = body("""
        <chapter id="top"><title>Top</title>
          <para>See <xref linkend="later"/>, <link linkend="later">the later part</link>,
          <xref linkend="sql-select"/> and
          <ulink url="https://example.invalid/x">the site</ulink>.</para>
          <sect1 id="later"><title>Later Part</title><para>x</para></sect1>
        </chapter>
    """)

    assert "See [Later Part](#later-part), [the later part](#later-part), sql-select and" in written
    assert "[the site](https://example.invalid/x)." in written


def test_a_cross_reference_finds_a_heading_with_a_menu_or_a_superscript() -> None:
    source = """
        <sect1 id="a">
          <title>Open <menuchoice><guimenu>File</guimenu><guimenuitem>New</guimenuitem></menuchoice>
            2<superscript>32</superscript></title>
          <para><xref linkend="a"/></para>
        </sect1>
    """
    article = converted_article(PAGE, convert(source))
    (chunk,) = MarkdownChunker().chunk(article)

    assert chunk.anchor
    assert f"[Open File > New 2^32](#{chunk.anchor})" in article.body


def test_a_cross_reference_finds_a_heading_whose_code_looks_like_a_link() -> None:
    source = """
        <sect1 id="s"><title><literal>[a](b)</literal> *c*</title>
          <para><xref linkend="s"/></para>
        </sect1>
    """
    article = converted_article(PAGE, convert(source))
    (chunk,) = MarkdownChunker().chunk(article)

    assert chunk.anchor == "ab-c"
    assert "](#ab-c)" in article.body


@pytest.mark.parametrize("opening", ["[", "[](", "![", "`", "*"])
def test_a_heading_of_openings_that_never_close_is_read_in_linear_time(opening: str) -> None:
    source = f"<sect1><title>{opening * 40_000}</title></sect1>"
    started = time.process_time()
    DocBookConverter().convert(PAGE, source, Files())

    assert time.process_time() - started < 5  # 40,000 brackets took 8 s, four times that for twice


def test_footnotes_images_quotes_and_dropped_elements() -> None:
    written = body("""
        <sect1><title>T</title>
          <indexterm><primary>hidden term</primary></indexterm>
          <remark>for authors</remark>
          <para>Fact<footnote><para>Source.</para></footnote> and <quote>words</quote>.</para>
          <figure><title>Plan</title>
            <mediaobject><imageobject><imagedata fileref="images/plan.svg"/></imageobject>
            <textobject><phrase>the plan</phrase></textobject></mediaobject></figure>
          <blockquote><para>Quoted.</para></blockquote>
        </sect1>
    """)

    assert "Fact[^1] and “words”." in written
    assert written.endswith("[^1]: Source.\n")
    assert "**Plan**: ![the plan](images/plan.svg)" in written
    assert "> Quoted." in written
    assert "hidden term" not in written
    assert "for authors" not in written


def test_entities_of_the_own_doctype_and_html_characters_are_expanded() -> None:
    converted = convert("""
        <?xml version="1.0"?>
        <!DOCTYPE book PUBLIC "-//OASIS//DTD DocBook XML V4.5//EN" "docbookx.dtd" [
          <!-- a comment with ] and > inside -->
          <!ENTITY product "<productname>Acme</productname> DB">
          <!ENTITY full "&product; &version;">
          <!ENTITY chapter SYSTEM "chapter.sgml">
          <!ENTITY % filelist SYSTEM "filelist.sgml">
          %filelist;
        ]>
        <book><title>&full; Docs</title>
          <para>&product;&mdash;fast&nbsp;and&hellip; &lt;safe&gt; &#x41;</para>
          &chapter;
        </book>
    """)

    assert converted.body.startswith("# Acme DB \\&version; Docs\n\n")
    assert "Acme DB\u2014fast\u00a0and\u2026 \\<safe> A" in converted.body
    assert "\\&chapter;" in converted.body  # a SYSTEM entity stays as written
    assert converted.problems == ("DocBook: undefined entities left as written: version, chapter",)


def test_an_entity_keeps_its_cdata_and_one_in_a_comment_is_not_declared() -> None:
    converted = convert("""
        <!DOCTYPE sect1 [
          <!-- <!ENTITY old "gone"> -->
          <!ENTITY less "<![CDATA[a < b]]>">
        ]>
        <sect1><title>T</title><para><literal>&less;</literal> &old;</para></sect1>
    """)

    assert "`a < b` &old;" in converted.body.replace("\\", "")
    assert "undefined entities left as written: old" in converted.problems[0]


def test_an_external_entity_is_never_read() -> None:
    files = Files()
    result = DocBookConverter().convert(
        PAGE,
        '<!DOCTYPE chapter [<!ENTITY secret SYSTEM "file:///etc/passwd">]>'
        "<chapter><title>T</title><para>&secret;</para></chapter>",
        files,
    )

    assert isinstance(result, ConvertedArticle)
    assert "\\&secret;" in result.body
    assert "root:" not in result.body
    assert files.asked == []


def test_entities_that_multiply_stop_at_the_expansion_cap_quickly() -> None:
    laughs = ['<!ENTITY l0 "lol">'] + [
        f'<!ENTITY l{n} "{f"&l{n - 1};" * 10}">' for n in range(1, 12)
    ]
    source = f"<!DOCTYPE chapter [{''.join(laughs)}]>"
    source += "<chapter><title>T</title><para>&l11;</para></chapter>"

    started = time.perf_counter()
    result = DocBookConverter().convert(PAGE, source, Files())

    assert time.perf_counter() - started < 5
    assert isinstance(result, ConvertedArticle)
    assert len(result.body) < 2 * _MAX_EXPANDED  # what stays as written adds a little
    assert any(f"stopped at {_MAX_EXPANDED} characters" in p for p in result.problems)


def test_entities_nested_too_deep_stay_as_written() -> None:
    chain = "".join(f'<!ENTITY e{n} "&e{n + 1};">' for n in range(_MAX_ENTITY_DEPTH + 2))
    source = f"<!DOCTYPE chapter [{chain}<!ENTITY e{_MAX_ENTITY_DEPTH + 2} 'end'>]>"
    source += "<chapter><title>T</title><para>&e0;</para></chapter>"

    converted = convert(source)

    assert f"\\&e{_MAX_ENTITY_DEPTH};" in converted.body
    assert any("nested more than" in p for p in converted.problems)


def test_docbook_5_with_a_namespace_and_a_file_of_several_sections() -> None:
    namespaced = body("""
        <article xmlns="http://docbook.org/ns/docbook" xmlns:xlink="http://www.w3.org/1999/xlink">
          <info><title>Quick Start</title></info>
          <section><title>Install</title><para>See <link xlink:href="https://example.invalid">it</link>.</para></section>
        </article>
    """)
    several = body("""
        <sect1 id="a"><title>First</title><para>1</para></sect1>
        <sect1 id="b"><title>Second</title><para>2 <xref linkend="a"/></para></sect1>
    """)

    assert namespaced.startswith(
        "# Quick Start\n\n## Install\n\nSee [it](https://example.invalid)."
    )
    assert several == "# First\n\n1\n\n# Second\n\n2 [First](#first)\n"


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (
            '<project xmlns="http://maven.apache.org/POM/4.0.0"><a/></project>',
            "root element <project>",
        ),
        ('<svg xmlns="http://www.w3.org/2000/svg"/>', "root element <svg>"),
        ('<!-- list -->\n<!ENTITY a SYSTEM "a.sgml">\n%other;\n', "no root element"),
        ("<date>2026</date><copyright/>", "root element <date>"),
    ],
)
def test_a_file_that_is_no_docbook_is_not_converted(source: str, reason: str) -> None:
    assert skipped(source) == f"not DocBook: {reason}"


@pytest.mark.parametrize(
    "source",
    [
        "<chapter><title>Old SGML<para>unclosed</chapter>",
        "<!DOCTYPE a><!DOCTYPE b><chapter><title>T</title></chapter>",
        '<!DOCTYPE a [<!ENTITY e "x"> <chapter><title>T</title></chapter>',
    ],
    ids=["sgml", "two-doctypes", "open-doctype"],
)
def test_a_file_that_is_not_well_formed_is_kept_verbatim(source: str) -> None:
    converted = DocBookConverter().convert(PAGE, source, Files())

    assert isinstance(converted, ConvertedArticle)
    assert converted.body.startswith("```xml\n")
    assert converted.problems == ("not valid DocBook XML; imported as plain text",)


@pytest.mark.parametrize(
    ("opening", "in_para"),
    [("<!--", True), ("<![CDATA[", True), ("<!ENTITY a ", False)],
    ids=["comments", "cdata", "declarations"],
)
def test_openings_that_never_close_are_read_in_linear_time(opening: str, in_para: bool) -> None:
    filler = opening * (2 * 2**20 // len(opening))
    source = f"<article><para>{filler}</para></article>" if in_para else filler
    started = time.perf_counter()
    converted = DocBookConverter().convert(PAGE, source, Files())

    assert time.perf_counter() - started < 2  # backtracking took minutes on a 200 KB file
    assert isinstance(converted, ConvertedArticle)
    assert converted.problems == ("not valid DocBook XML; imported as plain text",)


_SAMPLES = [
    "<!-- a --><![CDATA[b]]><!-- x",
    "<!--<![CDATA[x]]>",
    "<![CDATA[<!-- ]]> -->",
    "<!-- <![CDATA[ --> ]]>",
    "<!---->--><![CDATA[]]>]]><!--",
    "<![CDATA[ never <!-- a --> <!-- b",
    " %a; <!ENTITY b '>'> <!ENTITY c \"x'\" > %d;\ufeff",
    "<!ENTITY a 'x> %b;",
    '<!ENTITY a "x"<!ENTITY b>',
    '<!ENTITY\ta SYSTEM "a.sgml">\n<chapter/>',
]


@pytest.mark.parametrize("text", _SAMPLES)
def test_the_linear_scans_find_what_the_regular_expressions_did(text: str) -> None:
    protected = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>", re.DOTALL)
    declaration = re.compile(r"<!ENTITY\s(?:[^\"'>]|\"[^\"]*\"|'[^']*')*>|%[A-Za-z_][\w.-]*;")
    without = protected.sub("", text)

    assert protected_spans(text) == [m.span() for m in protected.finditer(text)]
    assert _only_declarations(without) == (not declaration.sub("", without).strip().strip("\ufeff"))


@pytest.mark.parametrize("depth", [_MAX_ELEMENT_DEPTH + 1, 50_000])
def test_a_file_nested_too_deep_is_kept_verbatim(depth: int) -> None:
    source = "<chapter>" + "<blockquote>" * depth + "x" + "</blockquote>" * depth + "</chapter>"
    started = time.perf_counter()
    converted = DocBookConverter().convert(PAGE, source, Files())

    assert time.perf_counter() - started < 2
    assert isinstance(converted, ConvertedArticle)
    assert converted.body.startswith("```xml\n")
    assert converted.problems == (
        f"elements nested more than {_MAX_ELEMENT_DEPTH} deep; imported as plain text",
    )


def test_many_nested_elements_docbook_does_not_name_are_read_in_linear_time() -> None:
    nested = ("<x>" * 30 + "y" + "</x>" * 30) * 10_000
    started = time.perf_counter()
    written = body(f"<chapter><title>T</title><para>{nested}</para></chapter>")

    assert time.perf_counter() - started < 10  # each element was looked at once per level
    assert written.count("y") == 10_000


def test_sixteen_levels_like_postgresql_s_deepest_page_still_convert() -> None:
    nested = "<blockquote>" * 14 + "<para>deep</para>" + "</blockquote>" * 14
    written = body(f"<chapter><title>T</title>{nested}</chapter>")

    assert "> " * 14 + "deep" in written


def test_cross_reference_titles_share_the_expansion_budget() -> None:
    title = "t" * 38_000
    refs = '<xref linkend="s"/> ' * 1_000
    source = f'<chapter><sect1 id="s"><title>{title}</title><para>{refs}</para></sect1></chapter>'
    started = time.perf_counter()
    converted = convert(source)

    assert time.perf_counter() - started < 5
    assert len(converted.body) < 2 * _MAX_EXPANDED + len(source)
    assert converted.body.count(title) <= _MAX_EXPANDED // len(title) + 1  # + the heading
    assert converted.body.rstrip().endswith(" s")  # past the budget: its id, not linked
    assert any(f"past {_MAX_EXPANDED} characters are not linked" in p for p in converted.problems)


def test_markdown_longer_than_the_limit_is_kept_verbatim() -> None:
    lines = "x\n" * 400_000
    nested = (
        "<blockquote>" * 30 + f"<programlisting>{lines}</programlisting>" + "</blockquote>" * 30
    )
    converted = DocBookConverter().convert(PAGE, f"<chapter>{nested}</chapter>", Files())

    assert isinstance(converted, ConvertedArticle)
    assert len(converted.body) < 2 * len(nested)
    assert converted.problems == (
        f"longer than {_MAX_WRITTEN} characters as Markdown; imported as plain text",
    )


def test_the_problem_line_is_capped() -> None:
    names = "".join(f"&undefined_entity_{n};" for n in range(100))
    converted = convert(f"<chapter><title>T</title><para>{names}</para></chapter>")

    (problem,) = converted.problems
    assert len(problem) <= MAX_MARKUP_REASON


def test_a_long_root_element_name_does_not_make_a_long_skip_reason() -> None:
    reason = skipped(f"<{'x' * 10_000}/>")

    assert reason.startswith("not DocBook: root element <xxx")
    assert len(reason) == MAX_MARKUP_REASON


@pytest.mark.parametrize(
    "language",
    ["sql&#10;# Out", "sql&#13;x", "sql x", " sql", "sql&#9;", "sql&#x85;", "sql&#x2028;", "a`b",
     "```", "~~~", "x" * 65, ""],
)  # fmt: skip
def test_a_listing_s_language_cannot_change_its_fence(language: str) -> None:
    listing = f'<programlisting language="{language}">SELECT 1;\n# a\n</programlisting>'
    written = body(f"<sect1><title>T</title>{listing}<para>After.</para></sect1>")

    assert written == "# T\n\n```\nSELECT 1;\n# a\n```\n\nAfter.\n"


@pytest.mark.parametrize("language", ["sql", "c++", "C#", "objective-c", "asp.net"])
def test_a_listing_s_language_is_kept(language: str) -> None:
    written = body(f'<sect1><title>T</title><screen language="{language}">x</screen></sect1>')

    assert f"```{language}\nx\n```" in written


def test_a_link_or_image_target_with_a_line_break_is_written_as_its_words() -> None:
    written = body("""
        <sect1><title>T</title>
          <para><ulink url="https://example.invalid/&#10;a">the site</ulink>.</para>
          <mediaobject><imageobject><imagedata fileref="a.png&#10;&#10;# Out"/></imageobject>
          <textobject><phrase>the plan</phrase></textobject></mediaobject>
        </sect1>
    """)

    assert written == "# T\n\nthe site.\n\nthe plan\n"


def test_an_xml_id_gives_a_section_its_anchor() -> None:
    written = body("""
        <article xmlns="http://docbook.org/ns/docbook" xml:id="top"><title>Top</title>
          <para>See <xref linkend="later"/> and <xref linkend="old"/>.</para>
          <section xml:id="later"><title>Later Part</title><para>x</para></section>
          <section xml:id="new" id="old"><title>Both</title><para>x</para></section>
        </article>
    """)

    assert "See [Later Part](#later-part) and [Both](#both)." in written


def test_a_glossary_s_see_entries_name_and_link_their_term() -> None:
    written = body("""
        <glossary id="g"><title>Glossary</title>
          <glossentry><glossterm>Data area</glossterm><glosssee otherterm="dir"/></glossentry>
          <glossentry id="dir"><glossterm>Data directory</glossterm>
            <glossdef><para>Where data is.</para>
              <glossseealso otherterm="none">Instance</glossseealso>
              <glossseealso>Cluster</glossseealso></glossdef></glossentry>
          <glossentry><glossterm>GMT</glossterm><glosssee otherterm="nowhere"/></glossentry>
          <glossentry><glossterm>Empty</glossterm><glosssee/></glossentry>
        </glossary>
    """)

    # the file's own terms are found through the version's index: see test_docbook_index
    assert "- **Data area**: See dir." in written
    assert "Where data is.\n\n  See also Instance.\n\n  See also Cluster." in written
    assert "- **GMT**: See nowhere." in written
    assert "- **Empty**" in written


def test_a_footnoteref_points_to_the_footnote_it_names() -> None:
    converted = convert("""
        <sect1><title>T</title>
          <para>Early<footnoteref linkend="b"/>.</para>
          <informaltable><tgroup cols="2"><tbody>
            <row><entry>x<footnote id="a"><para>In a table.</para></footnote></entry>
              <entry>y<footnoteref linkend="a"/></entry></row>
          </tbody></tgroup></informaltable>
          <para>Late<footnote id="b"><para>Later, as in<footnoteref linkend="a"/>.</para></footnote>
          and again<footnoteref linkend="b"/><footnoteref linkend="gone"/>.</para>
        </sect1>
    """)

    assert "Early[^1]." in converted.body
    assert "| x[^2] | y[^2] |" in converted.body
    assert "Late[^1] and again[^1]." in converted.body
    assert converted.body.endswith("[^1]: Later, as in[^2].\n\n[^2]: In a table.\n")
    assert converted.problems == ("DocBook: footnote not found: gone",)


def test_footnotes_that_refer_to_each_other_are_written_once() -> None:
    notes = "".join(
        f'<footnote id="n{n}"><para>note {n}<footnoteref linkend="n{(n + 1) % 20_000}"/></para>'
        "</footnote>"
        for n in range(20_000)
    )
    started = time.process_time()
    # the remark is not written, so only the references lead to its footnotes
    written = body(
        f"<sect1><title>T</title><remark>{notes}</remark>"
        '<para>x<footnoteref linkend="n0"/></para></sect1>'
    )

    assert time.process_time() - started < 10
    assert "\n[^1]: note 0[^2]\n" in written
    assert written.endswith("\n[^20000]: note 19999[^1]\n")


def test_bibliography_entries_keep_their_titles() -> None:
    written = body("""
        <bibliography><title>Bibliography</title>
          <bibliodiv><title>Books</title>
            <biblioentry id="b1"><title>The <acronym>SQL</acronym> Handbook</title>
              <subtitle>Using Variants</subtitle><edition>Fourth Edition</edition>
              <pubdate>2001</pubdate></biblioentry>
            <biblioentry><biblioset relation="article"><title>A Critique</title>
              <pubdate>1995</pubdate></biblioset>
              <biblioset relation="journal"><title>Record 18</title></biblioset></biblioentry>
            <biblioentry><title>Alone</title></biblioentry>
            <bibliomixed><abbrev>K</abbrev> A. Author, <title>Mixed In</title>, 1999;
              <bibliomset relation="book">in <title>A Set</title></bibliomset>.</bibliomixed>
          </bibliodiv>
        </bibliography>
    """)

    assert written == dedent("""\
        # Bibliography

        ## Books

        **The SQL Handbook. Using Variants**: Fourth Edition 2001

        **A Critique**: 1995

        **Record 18**

        **Alone**

        K A. Author, *Mixed In*, 1999; in *A Set*.
    """)


def test_an_image_without_a_file_is_its_text_alternative() -> None:
    written = body("""
        <sect1><title>T</title>
          <figure><title>Plan</title><mediaobject>
            <imageobject><imagedata><svg xmlns="http://www.w3.org/2000/svg"><text>no</text></svg>
            </imagedata></imageobject>
            <textobject><phrase>the plan</phrase></textobject>
            <textobject><para>Two rooms.</para><screen>+-+-+</screen></textobject>
            <caption><para>Drawn by hand.</para></caption></mediaobject></figure>
          <para>An <inlinemediaobject><textobject><phrase>arrow</phrase></textobject>
          </inlinemediaobject> here.</para>
          <mediaobject><alt>spoken</alt><imageobject/></mediaobject>
          <mediaobject><imageobject/></mediaobject>
        </sect1>
    """)

    assert written == dedent("""\
        # T

        **Plan**: the plan

        Two rooms.

        ```
        +-+-+
        ```

        Drawn by hand.

        An arrow here.

        spoken
    """)
