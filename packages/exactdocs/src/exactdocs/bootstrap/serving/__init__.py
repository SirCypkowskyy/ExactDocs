"""What REST and MCP need around the domains while they answer requests.

- ``rest``: the REST error envelope and the OpenAPI document.
- ``probes``: liveness and readiness probes, and the Host check that lets them through.
- ``tool_arguments``: MCP tool arguments taken as agents mean them (#573).
- ``usage_meter``: usage counting where REST and MCP serve reads, searches and answers.
- ``library_filters``: library list filters that need two domains.
- ``version_counts``: chunk counts of a library's versions list.
- ``library_texts``: the sources file's library title and description.
- ``release_check``: tell operators when a newer stable release exists (#736).
"""
