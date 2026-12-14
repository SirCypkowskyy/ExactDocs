The convention checker reads these Python fixtures without importing them. Ruff and ty skip
them because they break rules on purpose. The only expected output is in diagnostics.txt,
in the order of FIXTURE_PATHS in archcheck/constants/_paths.py. A good fixture contributes no diagnostics.
