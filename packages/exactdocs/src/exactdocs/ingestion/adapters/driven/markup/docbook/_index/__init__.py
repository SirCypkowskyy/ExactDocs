"""What the DocBook files of one version declare for each other (#1094, #863).

``DocBookIndexer`` reads the version's files before any is converted: the entities their DOCTYPEs
declare (with the parameter entity files these name) and every element with an ``id``. A
conversion then asks a ``Lookup`` for the names its own file does not define, and the lookup keeps
what it answered: that, and nothing else of the index, joins the article's key.
"""
