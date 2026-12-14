"""Usage domain (#510): daily counts of reads, searches and answers, reports and leaderboards.

It keeps one number per UTC day, account, API token, library and operation (read, search,
answer), and turns the counts into reports and an opt-in people leaderboard.

Public API for the composition root (``exactdocs.bootstrap``). Other domains must not import
this package: bootstrap counts the requests their driving adapters serve.

Docs: [Usage counts](https://sircypkowskyy.github.io/ExactDocs/architecture/usage/).
"""

from exactdocs.usage.module import UsageModule

__all__ = ["UsageModule"]
