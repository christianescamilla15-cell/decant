# Decant

[![ci](https://github.com/christianescamilla15-cell/decant/actions/workflows/ci.yml/badge.svg)](https://github.com/christianescamilla15-cell/decant/actions/workflows/ci.yml)
[![seguridad](https://github.com/christianescamilla15-cell/decant/actions/workflows/seguridad.yml/badge.svg)](https://github.com/christianescamilla15-cell/decant/actions/workflows/seguridad.yml)

[Español](README.md) · **English**

**How to prove that a new system does what the old one did.**

Decant rewrites an international payments system from SQL Server to .NET 10 and PostgreSQL, and compares the two value by
value until every difference is either zero or explained. Passing tests aren't enough: they were written by the same people
who may have misread the rule.

The bank is made up and so are its three years of transactions, with mistakes planted on purpose. The method comes from
real modernizations I worked on.

The code and the detailed docs are in Spanish; this page covers what you need to judge the project.

## What was compared and what came out

| Question | How it is answered | Result |
|---|---|---|
| Was the data copied correctly? | All 7 tables, byte by byte, after [the documented corrections](docs/parches.md) | 13.7 million cells: none missing, extra or changed |
| Can the new program calculate? | It gets what people typed in, never what the old one worked out | All 11 rules match 100% |
| Do the reports say the same? | Line by line, against the last one the old system published | 0 defects of ours. What differs is 181 payments confirmed later, and the time zone, which the old system leaves out |
| Can the comparison fail? | Six reports broken on purpose | All six fail |

One command repeats the comparison and writes [the report](paridad/informe/paridad.md).

## What went wrong, and why it helped

- **Having a program read the old code wasn't enough.** Over three rounds, 9 mistakes were planted without the analyzer's
  author knowing them, and it caught none ([the last round](radiografia/CONTROL_CIEGO_3.md)). Comparing what each program
  writes and what each query returns did catch the 6 that have an effect ([step 6 of the plan](docs/s3/PLAN.md)). That is
  why the comparison has the final say.
- **The comparison found a mistake in the new system:** 5 records in a different order, during the hour that repeats when
  daylight saving ends. It now has its own rule and test.
- **One of the old system's mistakes was copied on purpose.** It works out settlement times without daylight saving. Fixing
  that quietly would shift 41,414 times that somebody already accepted, so it is replicated, measured and left as a question
  for the business ([ADR 0006](docs/adr/0006-defectos-del-legado-se-replican-hasta-decidir.md)).

## How far it goes

| | |
|---|---|
| Done | The old system running, the analysis of its code, the new system and the comparison |
| Done, from the switchover rehearsal | Measuring the cut-off point two ways, loading month by month with a way back, and applying what was typed in that same day |
| Still missing | Both systems living side by side, the full switchover script in CI, and retiring what nobody uses ([plan](docs/s3/PLAN.md)) |

The API asks for no credentials: it is a local demo ([ADR 0012](docs/adr/0012-api-sin-autenticacion-en-el-alcance-de-la-demo.md)).

## With your own data

`paridad/` knows this bank's tables. [`cotejo/`](cotejo) knows none: it takes what each system exports as CSV, and a file
that says how to read it.

```
python -m cotejo cotejo/ejemplo/viejo.csv cotejo/ejemplo/nuevo.csv cotejo/ejemplo/reglas.toml
```

In the example it finds a payment with day and month swapped, and one that is only in the new system. It says they match
only if:

- every difference is zero, or is in the file with its reason and who accepted it;
- every column was compared, or it says why one wasn't;
- it passes its own test: it alters a row, column by column, and checks that it notices. That is how an explanation broad
  enough to hide a new error shows up.

It needs only Python 3.12, and its messages are in Spanish. With a million rows and six columns it found a one-cent
difference in 39 seconds, using 525 MB of memory, on a laptop. It doesn't connect to any database, and it doesn't compare
one row against several.

## Running it

Docker, Python 3.12 and the .NET 10 SDK. The commands are in the [Spanish README](README.md#cómo-ejecutar).

## License

[MIT](LICENSE).
