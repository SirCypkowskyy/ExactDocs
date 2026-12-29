"""What REST and MCP need around the domains while they answer requests.

- ``rest``: the REST error envelope and the OpenAPI document.
- ``error_response``, ``field_error``: the body of every REST error.
- ``request_id``: the ID of each HTTP request, in the answer and in the log (#1118).
- ``probes``: liveness and readiness probes, and the Host check that lets them through.
- ``probed``: what the probes read of the instance, so that ``serving`` names no container.
- ``tool_errors``: what an agent reads when an MCP tool or resource fails (#1200).
- ``tool_arguments``: MCP tool arguments taken as agents mean them (#573).
- ``usage_meter``: usage counting where REST and MCP serve reads, searches and answers.
- ``release_check``: tell operators when a newer stable release exists (#736).
"""
