# Grazioso Salvare Database Enhancement (CS-499 Milestone Four, Databases)

Enhances the CS-340 Project Two animal rescue dashboard
(`coursework/CS-340_Client-Server-Development/Project 2 Heath Davis/`,
January and February 2026): a PyMongo CRUD class and a Dash notebook that help
a rescue training company find suitable dogs in shelter records. The original
files are untouched. This directory is the enhanced version.

## What changed and why

| Area | Original | Enhanced |
|---|---|---|
| Create, Read, Update, Delete | All four existed. `delete({})` removed every record and `update({}, data)` changed every record. `create` wrote to a fixed collection. Failures printed a message and returned an empty result | New records and updates follow the same field rules, empty update and delete filters are refused, server-side script operators are rejected, and failures raise named errors |
| Credentials | Username and password typed into the notebook and formatted into a connection string | Settings come only from environment variables. The dashboard uses a read-only user; loading and editing use a separate user limited to one database. The server requires login |
| Rescue age ranges | Mountain or Wilderness used 20 to 300 weeks and Disaster or Tracking used 26 to 156 | Corrected to 26 to 156 and 20 to 300 |
| Breed names | Filters listed "Doberman Pinscher" and "Chesapeake Bay Retriever". The city data writes "Doberman Pinsch" and "Chesa Bay Retr", so neither could match this data | Both spellings are matched exactly |
| Indexes | None | Compound index for the rescue filters and an index for one animal's history, both measured |
| Analytics | One pie chart built from rows already loaded | Aggregation pipelines for outcome rates by breed and by rescue type, and time from intake to outcome |
| Audit trail | None | One log line per data or index operation (creating database users is not logged): time, user, operation, collection, field names, count, duration, status. No values and no passwords |
| Loading data | Done outside the project | A loader that handles the source file's quirks and changes nothing unless the whole file loads |
| Dashboard | Loaded every record into the browser. Custom paging, sorting and filtering were declared but not implemented | Paging and sorting run in the database. The chart counts every match with an aggregation. The text filter row is off |
| Tests | Manual notebooks | pytest suite against a real MongoDB server, using real shelter rows |

### Note on the age ranges

The correction follows the rescue criteria as published in
[a public transcription of the project brief](https://github.com/morgval/GS-Dashboard)
and a second project's
[mountain](https://mintlify.wiki/apursley2012/rescue-retriever/programs/mountain-rescue) and
[disaster](https://mintlify.wiki/apursley2012/rescue-retriever/programs/disaster-rescue)
profiles. These are not the official course document, which I did not have. No
code was copied from them. On the full data, with breed names held the same, the
original ranges included 96 outcome records that did not qualify for Mountain or
Wilderness Rescue and left out 86 that qualified for Disaster or Individual
Tracking.

### Correction to the code review

The Module 2 code-review video showed an earlier file,
`CRUD_Python_Module.py`, and said Update and Delete were missing and that the
notebook did not match the class constructor. Both were already resolved in the
final submitted version, `CRUD_Python_Module (2).py`. The hardcoded password in
the notebook was a real finding and is fixed here.

## Data

City of Austin open data, public domain, 2013-10-01 to 2025-05-05:
[Animal Center Outcomes](https://data.austintexas.gov/d/9t4d-g238) and
[Animal Center Intakes](https://data.austintexas.gov/d/wter-evkm). The full
files are not committed; `scripts/download_data.py` fetches them. The course
used a smaller extract that is not included here.

| File | Rows read | Loaded | Identical duplicates dropped | Born after outcome | Date-only times |
|---|---|---|---|---|---|
| outcomes | 173,775 | 173,749 | 26 | 33 | 3,787 |
| intakes | 173,812 | 173,776 | 36 | 0 | 0 |

Outcome timestamps arrive in two text forms, with and without a `-05:00` suffix,
and intake timestamps use a third. Age in weeks is calculated from birth date
and outcome date, and left empty when the birth date is later than the outcome.

## Setup

Requires Python 3.12 and MongoDB 6.0 or newer.

```
pip install -r requirements.txt
```

1. Copy the names in `.env.example` into your environment and choose your own
   passwords. In PowerShell, a file of `NAME=value` lines can be loaded with:

   ```powershell
   Get-Content $HOME\.grazioso.env | Where-Object { $_ -match '^\w+=' } |
     ForEach-Object { $name, $value = $_ -split '=', 2; Set-Item "env:$name" $value }
   ```

2. Start a new server with login required:

   ```
   mongod --dbpath <empty folder> --bind_ip 127.0.0.1 --port 27017 --auth
   ```

3. Prepare and load:

   ```
   python scripts/download_data.py
   python scripts/setup_database.py
   python scripts/load_data.py
   ```

4. Open `dashboard/ProjectTwoDashboard.ipynb` in Jupyter and run it, or browse to
   `http://127.0.0.1:8050` after running it.

Optional: `python scripts/benchmark_indexes.py` and
`python scripts/run_analytics.py` rewrite the files in `results/`.

## Tests

Set `MONGOD_PATH` to the full path of the `mongod` program, then:

```
python -m pytest
```

169 tests start a temporary server with login enabled and remove it afterward.
The sample rows in `tests/data` are copied unchanged from the Austin files and
include a repeat visitor, both timestamp forms, a date-only outcome, a birth
date after the outcome, duplicates, and an abbreviated breed name. The Dash warning that its built-in table
will be removed in a future major version is expected.

Deliberate-breakage check: each behavior below was broken in a copy of the
project to confirm the tests notice.

| Broken on purpose | Tests that failed |
|---|---|
| Empty-filter guard removed | 4 |
| Date-only sort adjustment removed | 5 |
| Mountain and Disaster age ranges swapped back | 7 |

## Measured results

Intel Pentium Silver N5030 at 1.1 GHz, 8 GB memory, MongoDB 6.0.14 with a 0.25 GB
cache, 173,749 outcome records. Median of 15 runs after a warm-up run, measured
from Python. Full table in [`results/benchmark.md`](results/benchmark.md).

| Water Rescue filter | Documents examined | Index keys examined | Median |
|---|---|---|---|
| No index | 173,749 | 0 | 466.03 ms |
| Chosen index: sex, breed, age | 278 | 283 | 13.32 ms |
| Same fields, age first | 278 | 52,902 | 323.34 ms |

Field order matters. With the age range first, the database examined the same 278
documents but had to walk 52,902 index entries to find them. With the exact
matches first it walked 283. The other two rescue filters show the same pattern.
Looking up the busiest animal's 33 visits went from 389.93 ms to 1.73 ms with the
history index.

Rescue candidates and how they left the shelter
([`results/analytics.md`](results/analytics.md)):

| Rescue type | Outcomes | Adoption | Transfer | Return to owner |
|---|---|---|---|---|
| Water | 278 | 9.0% | 56.5% | 28.1% |
| Mountain or Wilderness | 300 | 6.0% | 15.7% | 74.3% |
| Disaster or Individual Tracking | 322 | 4.7% | 20.5% | 69.9% |

These count outcome records, not distinct animals (271, 280 and 291 animals). Most Mountain and Disaster
candidates went back to an owner, so they were unlikely to be available to the
organization.

### Pairing intakes with outcomes

13,486 animals have more than one outcome, so matching on animal ID alone would
pair every intake with every outcome. The pipeline combines both collections,
orders each animal's events by time, and pairs an outcome with the event just
before it only when that event is an intake. A date-only outcome sorts at the
end of its day. It paired 172,547 visits, left 1,202 outcomes and 1,229 intakes
unpaired, took 14.6 seconds, and matched a separate plain Python version exactly.

## Limitations

- The Austin data has no coordinates, so the map shows no markers.
- Breed matching is exact, as in the original. All 278 Water Rescue results are
  Labrador Retriever Mix: no Newfoundland or Chesapeake meets the sex and age
  criteria. Other mixes of the listed breeds are not included.
- The unfiltered breed chart reads every record and took about 5 seconds on this
  machine. A rescue filter's chart took about 0.1 seconds.
- Sorting a column without an index slows down on late pages; the last pages of
  the unfiltered table took about 1.7 seconds.
- The history index speeds up one animal's lookup, not the pairing pipeline,
  which reads every record.
- The empty-filter guard cannot recognize a non-empty filter that still matches
  everything.
- The server in these instructions is for local use and does not use TLS.
- Dash marks `dash_table` for removal in a future major version.

## Layout

| Path | Purpose |
|---|---|
| `grazioso/` | Settings, validation, CRUD, audit log, loader, indexes, analytics, dashboard data |
| `scripts/` | Download, set up users, load, benchmark, analytics |
| `dashboard/` | The dashboard notebook and logo |
| `tests/` | Tests, sample rows and a second pairing method used as a check |
| `results/` | Output of the recorded runs |
