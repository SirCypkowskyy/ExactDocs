"""What a version's DocBook files take from each other: entities (#1094) and titles (#863)."""

import hashlib
import itertools
import time
from collections.abc import Mapping
from pathlib import PurePosixPath

import pytest

from exactdocs.ingestion.adapters.driven.markdown_chunker import MarkdownChunker
from exactdocs.ingestion.adapters.driven.markup.docbook import DocBookConverter, DocBookIndexer
from exactdocs.ingestion.constants import MAX_INCLUDES
from exactdocs.ingestion.constants._markup import (
    _MAX_ENTITY_DEPTH,
    _MAX_EXPANDED,
    _MAX_FOLDERS,
    _MAX_INDEXED,
)
from exactdocs.ingestion.constants._models import MAX_FILE_SECONDS
from exactdocs.ingestion.constants._restructuredtext import _MAX_PARAMETER_REFERENCES
from exactdocs.ingestion.errors import FileTooSlowError
from exactdocs.ingestion.models import (
    ConvertedArticle,
    IncludeRefused,
    converted_article,
    converted_key,
)
from exactdocs.ingestion.models._articles._parsing import _time_limit as time_limit_code


class Files:
    """A fake ``IncludedFiles`` over a version's files, within the limit on their number."""

    def __init__(self, files: Mapping[str, str]) -> None:
        self.files = files
        self.asked: list[str] = []

    def read(self, path: str) -> str | IncludeRefused:
        self.asked.append(path)
        if len(self.asked) > MAX_INCLUDES:
            return IncludeRefused(reason=f"more than {MAX_INCLUDES} files included")
        text = self.files.get(path)
        return IncludeRefused(reason="not among the imported files") if text is None else text


def indexed(files: Mapping[str, str], reader: Files | None = None) -> DocBookConverter:
    articles = [(p, t) for p, t in files.items() if p.endswith((".sgml", ".xml"))]
    return DocBookIndexer().index(articles, reader or Files(files))


def converted(files: Mapping[str, str], path: str) -> ConvertedArticle:
    result = indexed(files).convert(path, files[path], Files(files))
    assert isinstance(result, ConvertedArticle), result
    return result


def body(files: Mapping[str, str], path: str = "doc/ch.sgml") -> str:
    return converted(files, path).body


def book(declarations: str) -> str:
    return f"<!DOCTYPE book [\n{declarations}\n]>\n<book><title>B</title></book>"


def chapter(text: str, title: str = "C") -> str:
    return f"<chapter><title>{title}</title><para>{text}</para></chapter>"


# Entities


def test_a_chapter_expands_what_the_book_declares_in_its_text_and_titles() -> None:
    files = {
        "doc/book.sgml": book('<!ENTITY v "18.1"><!ENTITY name "Acme &v;">'),
        "doc/ch.sgml": chapter("&name; &mdash; x", title="What &name; does"),
    }

    article = converted(files, "doc/ch.sgml")

    assert article.body == "# What Acme 18.1 does\n\nAcme 18.1 — x\n"
    assert article.problems == ()


def test_a_file_s_own_declaration_wins_then_the_nearest_book_s() -> None:
    files = {
        "a/book.sgml": book('<!ENTITY v "far">'),
        "ja/book.sgml": book('<!ENTITY v "near">'),
        "ja/ref/ch.sgml": chapter("&v;"),
        "ja/ref/own.sgml": '<!DOCTYPE chapter [<!ENTITY v "own">]>' + chapter("&v;"),
        "ja/ref/a.sgml": '<!DOCTYPE chapter [<!ENTITY w "a chapter\'s">]>' + chapter("&v;"),
        "zz/ch.sgml": chapter("&v; &w;"),
    }

    assert "near" in body(files, "ja/ref/ch.sgml")
    assert "own" in body(files, "ja/ref/own.sgml")
    # neither book is nearer: the first path; w: no book declares it, a chapter does
    assert "far a chapter's" in body(files, "zz/ch.sgml")


def test_only_the_doctype_of_a_docbook_file_declares_for_others() -> None:
    files = {
        "doc/a.xml": '<!DOCTYPE project [<!ENTITY v "maven">]><project/>',
        "doc/b.sgml": '<!DOCTYPE book [<!ENTITY v "never closes"',
        "doc/c.sgml": '<!ENTITY v "a file of declarations no book names">',
        "doc/ch.sgml": chapter("&v;"),
    }

    article = converted(files, "doc/ch.sgml")

    assert "\\&v;" in article.body
    assert article.problems == ("DocBook: undefined entities left as written: v",)


def test_parameter_entity_files_are_read_through_each_other_and_once() -> None:
    files = {
        "doc/book.sgml": book(
            '<!ENTITY % all SYSTEM "ents/all.ent"> %all;'
            "<!ENTITY % pub PUBLIC '-//X//EN' 'ents/pub.ent'> %pub; %unknown;"
            '<!ENTITY % inline "<!-- x -->"> %inline;'
        ),
        "doc/book2.sgml": book('<!ENTITY % all SYSTEM "ents/all.ent"> %all;'),
        "doc/ents/all.ent": (
            '<!-- <!ENTITY v "commented out"> --><!ENTITY v "1">'
            '<!ENTITY % more SYSTEM "more.ent"> %more; %more;'
        ),
        "doc/ents/more.ent": (  # a cycle, back to the file that names it
            '<!ENTITY % back SYSTEM "all.ent"> %back; <!ENTITY w "2"><!ENTITY v "later">'
        ),
        "doc/ents/pub.ent": '<!ENTITY p "3">',
        "doc/ch.sgml": chapter("&v; &w; &p;"),
    }
    reader = Files(files)
    article = indexed(files, reader).convert("doc/ch.sgml", files["doc/ch.sgml"], reader)

    assert isinstance(article, ConvertedArticle)
    assert "1 2 3" in article.body
    assert reader.asked == ["doc/ents/all.ent", "doc/ents/pub.ent", "doc/ents/more.ent"]


@pytest.mark.parametrize(
    ("file", "reason"),
    [
        ("version.ent", "not among the imported files"),
        ("https://example.invalid/v.ent", "not a path inside the repository"),
        ("../../v.ent", "not a path inside the repository"),
        ("../.git/config", "not a path inside the repository"),
        ("book.sgml", "it includes itself"),
    ],
)
def test_a_declaration_file_that_is_not_read_is_named_in_the_book_that_needs_it(
    file: str, reason: str
) -> None:
    source = f'<!DOCTYPE book [<!ENTITY % v SYSTEM "{file}"> %v;]><book><title>&v;</title></book>'
    article = converted({"doc/book.sgml": source}, "doc/book.sgml")

    assert article.problems == (
        f"DocBook: undefined entities left as written: v; entities of {file} not read: {reason}",
    )


def test_a_file_entity_stays_as_written_and_is_named_only_when_its_file_is_not_imported() -> None:
    files = {
        "doc/book.sgml": (
            '<!DOCTYPE book [<!ENTITY % list SYSTEM "ref/list.sgml"> %list;]>'
            "<book><title>B</title><para>&parallel; &gone;</para></book>"
        ),
        "doc/ref/list.sgml": (
            '<!ENTITY parallel SYSTEM "parallel.sgml"><!ENTITY gone SYSTEM "gone.sgml">'
        ),
        "doc/ref/parallel.sgml": chapter("x"),
    }

    article = converted(files, "doc/book.sgml")

    # HTML has a character of that name too; the book's file is what it means here
    assert "\\&parallel; \\&gone;" in article.body
    assert article.problems == ("DocBook: undefined entities left as written: gone",)
    assert article.used == ("entity parallel",)


def test_the_limits_on_expansion_hold_for_what_a_book_declares() -> None:
    bomb = "".join(f'<!ENTITY e{n} "{f"&e{n - 1};" * 10}">' for n in range(1, 8))
    loop = '<!ENTITY a "&b;"><!ENTITY b "&a;">'
    files = {
        "doc/book.sgml": book(f'<!ENTITY e0 "{"x" * 1_000}">{bomb}{loop}'),
        "doc/ch.sgml": chapter("&e7;"),
        "doc/loop.sgml": chapter("&a;"),
    }
    started = time.perf_counter()
    big, looped = converted(files, "doc/ch.sgml"), converted(files, "doc/loop.sgml")

    assert time.perf_counter() - started < 10
    assert len(big.body) < 2 * _MAX_EXPANDED
    assert any(f"stopped at {_MAX_EXPANDED}" in p for p in big.problems)
    assert any(f"more than {_MAX_ENTITY_DEPTH} deep" in p for p in looped.problems)


@pytest.mark.parametrize(
    "opening",
    [
        "<!ENTITY a ",
        "<!ENTITY % a SYSTEM '",
        '<!ENTITY a PUBLIC "x" "',
        '<!ENTITY a PUBLIC "',
        "<!ENTITY a" + " " * 1_000,
        "%a",
        "<!--",
    ],
)
def test_declarations_that_never_close_are_read_in_linear_time(opening: str) -> None:
    text = opening * (2 * 2**20 // len(opening))
    files = {
        "doc/a.sgml": book('<!ENTITY % e SYSTEM "e.ent"> %e;'),
        "doc/b.sgml": f"<!DOCTYPE book [{text}",
        "doc/e.ent": text,
    }
    started = time.perf_counter()
    indexed(files)

    assert time.perf_counter() - started < 5


def test_many_books_of_one_large_declaration_file_are_read_in_linear_time() -> None:
    entities = "".join(f'<!ENTITY e{n} "v">' for n in range(50_000))
    many = "".join(f'<!ENTITY % p{n} SYSTEM "e.ent"> %p{n};' for n in range(200))
    files = {f"doc/{n}.sgml": book(f'<!ENTITY % e SYSTEM "e.ent"> %e; {many}') for n in range(500)}
    files |= {"doc/e.ent": entities, "doc/ch.sgml": chapter("&e49999;")}
    started = time.perf_counter()

    assert "v" in body(files)
    assert time.perf_counter() - started < 10


def test_references_to_declaration_files_stop_at_a_limit_for_the_version() -> None:
    refs = "".join(f'<!ENTITY % p{n} SYSTEM "gone{n}.ent"> %p{n};' for n in range(MAX_INCLUDES + 9))
    source = book(refs)
    count = _MAX_PARAMETER_REFERENCES // MAX_INCLUDES + 50
    reader = Files({})
    started = time.perf_counter()
    index = indexed({f"doc/{n:05}.sgml": source for n in range(count)}, reader).index

    assert time.perf_counter() - started < 30
    assert len(reader.asked) == MAX_INCLUDES  # each file is asked for once
    assert len(index.unread["doc/00000.sgml"]) == MAX_INCLUDES
    assert index.unread[f"doc/{count - 1:05}.sgml"] == []


# Cross references

REFENTRY = """<refentry id="sql-create"><refmeta>
<refentrytitle>CREATE TABLE</refentrytitle></refmeta>
<refnamediv><refname>CREATE TABLE</refname><refpurpose>make one</refpurpose></refnamediv>
<refsect1><title>Parameters</title><variablelist>
<varlistentry id="p-name"><term><replaceable>name</replaceable></term><listitem><para>n</para>
</listitem></varlistentry>
<varlistentry id="p-with" xreflabel="WITH
 clause"><term>WITH (x)</term><listitem><para>w</para></listitem></varlistentry>
</variablelist><para id="bare">x</para></refsect1></refentry>"""


@pytest.mark.parametrize(
    ("reference", "written"),
    [
        ('<xref linkend="sql-create"/>', "[CREATE TABLE](ref/create.sgml#create-table)"),
        ('<link linkend="sql-create">the <command>x</command></link>',
         "[the `x`](ref/create.sgml#create-table)"),
        ('<xref linkend="p-name"/>', "[name](ref/create.sgml#parameters)"),
        ('<xref linkend="p-with"/>', "[WITH clause](ref/create.sgml#parameters)"),
        ('<xref linkend="bare"/>', "[bare](ref/create.sgml#parameters)"),
        ('<xref linkend="sql-create" endterm="words"/>',
         "[Making it](ref/create.sgml#create-table)"),
        ('<xref linkend="sql-create" endterm="gone"/>',
         "[CREATE TABLE](ref/create.sgml#create-table)"),
        ('<xref linkend="nowhere"/>', "nowhere"),
        ('<link linkend="nowhere">words</link>', "words"),
    ],
)  # fmt: skip
def test_a_cross_reference_shows_and_links_its_target_in_another_file(
    reference: str, written: str
) -> None:
    files = {
        "doc/ch.sgml": chapter(f"See {reference}."),
        "doc/names.sgml": '<chapter><title id="words">Making <emphasis>it</emphasis></title>'
        "</chapter>",
        "doc/ref/create.sgml": REFENTRY,
    }

    article = converted(files, "doc/ch.sgml")

    assert article.body == f"# C\n\nSee {written}.\n"
    assert article.problems == ()
    assert bool(article.used) == ("](" in written)


def test_an_element_of_the_file_itself_is_linked_by_its_section() -> None:
    files = {
        "doc/a.sgml": '<chapter><title>A</title><table id="t"><title>Other</title></table>'
        "</chapter>",
        "doc/ch.sgml": '<chapter><title>C</title><sect1 id="s"><title>S</title>'
        '<para><xref linkend="t"/> <xref linkend="s"/></para>'
        '<table id="t"><title>Mine</title></table></sect1></chapter>',
    }

    article = converted(files, "doc/ch.sgml")

    assert "[Mine](#s) [S](#s)" in article.body
    assert article.used == ("reference [Mine](#s)",)


def test_an_xml_id_is_found_from_another_file() -> None:
    files = {
        "doc/ch.sgml": chapter('<xref linkend="s"/>, <link linkend="t">here</link>'),
        "doc/five.sgml": '<article xmlns="http://docbook.org/ns/docbook"><title>Five</title>'
        '<section xml:id="s"><title>Set Up</title><para xml:id="t">x</para></section></article>',
    }

    assert "[Set Up](five.sgml#set-up), [here](five.sgml#set-up)" in body(files)


def test_a_glossary_s_see_entry_links_the_term_it_names() -> None:
    entries = (
        '<glossentry><glossterm>Data area</glossterm><glosssee otherterm="dir"/></glossentry>'
        '<glossentry id="dir"><glossterm>Data directory</glossterm><glossdef><para>Files.</para>'
        '<glossseealso otherterm="chapter-t"/></glossdef></glossentry>'
    )
    files = {
        "doc/glossary.sgml": f"<glossary><title>Glossary</title>{entries}</glossary>",
        "doc/ch.sgml": '<chapter id="chapter-t"><title>Storage</title></chapter>',
    }

    written = body(files, "doc/glossary.sgml")

    assert "- **Data area**: See [Data directory](#glossary)." in written
    assert "See also [Storage](ch.sgml#storage)." in written


def test_an_id_in_several_files_is_the_nearest_one() -> None:
    files = {
        f"{lang}/{name}.sgml": f'<chapter id="{name}"><title>{lang} {name}</title>'
        f'<para><xref linkend="b"/></para></chapter>'
        for lang in ("en", "ja")
        for name in ("a", "b")
    }

    assert "[ja b](b.sgml#ja-b)" in body(files, "ja/a.sgml")
    assert "[en b](b.sgml#en-b)" in body(files, "en/a.sgml")


def test_a_link_finds_the_heading_the_chunker_makes_of_repeated_and_expanded_titles() -> None:
    files = {
        "doc/book.sgml": book('<!ENTITY v "18">'),
        "doc/ch.sgml": chapter('<xref linkend="second"/>'),
        "doc/my (own).sgml": "<chapter><title>T</title>"
        "<sect1><title>New in &v;</title><para>x</para></sect1>"
        '<sect1 id="second"><title>New in &v;</title><para>y</para></sect1></chapter>',
    }
    target = converted_article("doc/my (own).sgml", converted(files, "doc/my (own).sgml"))

    assert MarkdownChunker().chunk(target)[-1].anchor == "new-in-18-1"
    assert "[New in 18](my%20%28own%29.sgml#new-in-18-1)" in body(files)


def test_titles_that_refer_to_each_other_keep_their_anchors() -> None:
    files = {
        "doc/a.sgml": '<chapter id="a"><title>See <xref linkend="b"/></title>'
        '<para><xref linkend="b"/></para></chapter>',
        "doc/b.sgml": '<chapter id="b"><title>And <xref linkend="a"/></title>'
        '<para><xref linkend="a"/></para></chapter>',
    }

    written = body(files, "doc/a.sgml")

    assert written.startswith("# See b\n")
    assert "](b.sgml#and-a)" in written


# The key


def used(files: Mapping[str, str], path: str = "doc/ch.sgml") -> tuple[str, ...]:
    return converted(files, path).used


def test_an_article_s_key_holds_only_what_it_took_from_other_files() -> None:
    files = {
        "doc/book.sgml": book('<!ENTITY v "1"><!ENTITY other "x">'),
        "doc/ch.sgml": chapter('&v; <xref linkend="t"/> <xref linkend="nowhere"/> &nothing;'),
        "doc/plain.sgml": chapter("&mdash; x"),
        "doc/t.sgml": '<chapter id="t"><title>T</title><sect1 id="u"><title>U</title></sect1>'
        "</chapter>",
    }
    before = used(files)

    assert before == ("entity v\x001", "reference [T](t.sgml#t)")
    assert used(files, "doc/plain.sgml") == ()
    for old, new, moved in [
        ('other "x"', 'other "y"', False),
        ("<title>U<", "<title>V<", False),
        ('v "1"', 'v "2"', True),
        ("<title>T<", "<title>New<", True),
    ]:
        changed = {p: t if p == "doc/ch.sgml" else t.replace(old, new) for p, t in files.items()}
        assert (used(changed) != before) == moved, old


def test_an_article_that_takes_nothing_has_the_key_it_had() -> None:
    digest = hashlib.sha256(b"exactdocs restructuredtext\0v1\0a.rst\0text\0b.rst\0x\0")

    assert converted_key("a.rst", "text", [("b.rst", "x")], "v1") == digest.hexdigest()
    assert converted_key("a.rst", "text", [("b.rst", "x")], "v1", ["used"]) != digest.hexdigest()
    # 3: a carriage return in a listing ends its line (#1186)
    assert DocBookConverter().version == "docbook 3"


# The index's own limits


def test_the_index_stops_growing_and_the_article_says_so() -> None:
    long = 1_000_000  # characters of a title, and of its anchor
    files = {"doc/a.sgml": book(f'<!ENTITY big "{"t" * long}">')}
    last = _MAX_INDEXED // (2 * long)
    files |= {
        f"doc/t{n:02}.sgml": f'<chapter id="t{n}"><title>&big;</title></chapter>'
        for n in range(last + 1)
    }
    files["doc/ch.sgml"] = chapter(f'<xref linkend="t0"/> <xref linkend="t{last}"/>')
    converter = indexed(files)
    article = converter.convert("doc/ch.sgml", files["doc/ch.sgml"], Files(files))

    assert isinstance(article, ConvertedArticle)
    assert converter.index.targets.full
    assert len(converter.index.targets.files) < len(files)
    assert "](t00.sgml#" in article.body
    assert article.body.endswith(f" t{last}\n")
    assert article.problems == ("DocBook: not every id of the version is indexed",)


def test_titles_of_other_files_share_the_article_s_budget() -> None:
    files = {
        "doc/ch.sgml": chapter('<xref linkend="t"/> ' * 1_000),
        "doc/t.sgml": f'<chapter id="t"><title>{"t" * 38_000}</title></chapter>',
    }
    article = converted(files, "doc/ch.sgml")

    assert len(article.body) < 3 * _MAX_EXPANDED
    assert any(f"past {_MAX_EXPANDED} characters are not linked" in p for p in article.problems)


def test_one_id_in_many_files_and_many_ids_in_one_are_read_in_linear_time() -> None:
    files = {
        f"doc/{n:04}.sgml": chapter("x").replace("<para", '<para id="same"') for n in range(3_000)
    }
    ids = "".join(f'<sect1 id="s{n}"><title>T</title></sect1>' for n in range(20_000))
    files["doc/ids.sgml"] = f"<chapter><title>I</title>{ids}</chapter>"
    refs = "".join(f'<xref linkend="s{n}"/> <xref linkend="same"/> ' for n in range(20_000))
    files["doc/ch.sgml"] = chapter(refs)
    started = time.perf_counter()
    written = body(files)

    assert time.perf_counter() - started < 20
    assert "[T](ids.sgml#t-19999)" in written
    assert "[same](0000.sgml#c)" in written


def test_a_very_deep_path_looks_in_a_limited_number_of_folders() -> None:
    deep = "/".join(["d"] * 1_000)
    files = {
        "d/book.sgml": book('<!ENTITY v "found">'),
        f"{deep}/ch.sgml": chapter("&v; " + "".join(f"&n{n};" for n in range(100_000))),
    }
    started = time.perf_counter()
    converter = indexed(files)
    article = converter.convert(f"{deep}/ch.sgml", files[f"{deep}/ch.sgml"], Files(files))

    assert time.perf_counter() - started < 10
    assert isinstance(article, ConvertedArticle)
    assert "found" in article.body
    assert len(PurePosixPath(f"{deep}/ch.sgml").parents) > _MAX_FOLDERS


# Time limit


def test_a_file_whose_declarations_take_too_long_is_left_out_of_the_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [0.0]
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: clock[0])

    class SlowFiles(Files):
        """Reading a file of declarations uses up the time of the book that names it."""

        def read(self, path: str) -> str | IncludeRefused:
            clock[0] += MAX_FILE_SECONDS + 1
            return super().read(path)

    files = {
        "doc/a.sgml": book(
            '<!ENTITY % e SYSTEM "e.ent"> %e; <!ENTITY % f SYSTEM "f.ent"> %f; <!ENTITY own "x">'
        ),
        "doc/b.sgml": book('<!ENTITY other "words">'),
        "doc/ch.sgml": '<!DOCTYPE chapter [<!ENTITY a SYSTEM "a.sgml">]>'
        + chapter("&other; &own; &a;"),
        "doc/e.ent": "",
        "doc/f.ent": "",
    }
    reader = SlowFiles(files)
    converter = indexed(files, reader)

    assert reader.asked == ["doc/e.ent"]
    with pytest.raises(FileTooSlowError):
        converter.convert("doc/a.sgml", files["doc/a.sgml"], Files(files))
    result = converter.convert("doc/ch.sgml", files["doc/ch.sgml"], Files(files))
    assert isinstance(result, ConvertedArticle)
    assert "words" in result.body
    assert result.problems == ("DocBook: undefined entities left as written: own, a",)


def test_a_file_whose_titles_take_too_long_is_no_target(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = itertools.count()  # a second passes at every look: long files run out of time
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: next(clock))
    sections = "<sect1><title>S</title></sect1>" * MAX_FILE_SECONDS
    files = {
        "doc/ch.sgml": '<!DOCTYPE chapter [<!ENTITY file SYSTEM "long.sgml">]>'
        + chapter('<xref linkend="long"/> <xref linkend="short"/> &file;'),
        "doc/long.sgml": f'<chapter id="long"><title>Long</title>{sections}</chapter>',
        "doc/short.sgml": '<chapter id="short"><title>Short</title></chapter>',
    }
    converter = indexed(files)

    with pytest.raises(FileTooSlowError):
        converter.convert("doc/long.sgml", files["doc/long.sgml"], Files(files))
    result = converter.convert("doc/ch.sgml", files["doc/ch.sgml"], Files(files))
    assert isinstance(result, ConvertedArticle)
    assert "[Short](short.sgml#short)" in result.body
    assert "long.sgml" not in result.body
    assert "undefined entities left as written: file" in result.problems[0]


def test_a_file_out_of_time_while_its_declarations_are_read_stops_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = itertools.count()  # a second passes at every look: long files run out of time
    monkeypatch.setattr(time_limit_code, "thread_time", lambda: next(clock))
    many = '<!ENTITY a "x">' * MAX_FILE_SECONDS
    files = {"doc/a.sgml": book(f'{many} <!ENTITY % e SYSTEM "e.ent"> %e;'), "doc/e.ent": ""}
    reader = Files(files)
    indexed(files, reader)

    assert reader.asked == []
