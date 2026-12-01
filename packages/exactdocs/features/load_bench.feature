Feature: A load benchmark measures search throughput on SQLite and on PostgreSQL
  As an operator deciding between SQLite and PostgreSQL
  I want searches per second and latency measured under load on each
  So that I know roughly what one process serves and what more processes add

  Scenario: Without a PostgreSQL server the benchmark measures SQLite and says PostgreSQL was skipped
    When the load benchmark runs on a tiny corpus without a PostgreSQL server
    Then it reports searches per second and p50, p95 and p99 latency for one SQLite process over REST and MCP
    And every search answered and the checked queries found something
    And it says PostgreSQL was skipped because no server was given
    And the report names the machine, the database versions, the corpus size and the ExactDocs commit

  @integration @postgres
  Scenario: With a PostgreSQL server it measures each number of processes behind one address
    When the load benchmark runs on a tiny corpus with a PostgreSQL server and 1 and 2 processes
    Then it reports one SQLite process and 1 and 2 PostgreSQL processes over REST and MCP
    And PostgreSQL's full-text search or pg_search answered
