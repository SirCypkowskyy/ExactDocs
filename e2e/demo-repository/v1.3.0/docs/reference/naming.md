# Naming conventions

How names are spelled across Acme Payments.

## snake_case

Python parameters and fields use `snake_case`, for example `api_key`.

## camelCase

JSON payloads use `camelCase`, for example `idempotencyKey`.

## Command-line options

Options of the `acme` command start with two dashes, for example `--dry-run`.

## Dotted names

`acme.payments.charge` is the function `charge` in the module `payments` of the package `acme`.
