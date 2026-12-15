# parts-book

A repair technician quotes a labour charge, a visit charge and a list of parts
at his prices. You look the parts up and find them cheaper. This keeps both
sides of that: the quote, and the prices you found, and it works out the
markup on each part and on the whole job, with a flag when a part is priced
far above the cheapest price you found yourself.

Zero dependencies. Python 3.9+. Single file. Data lives in one JSON store
written with atomic replace.

## The itch

Razorpay's [Fix My Itch](https://razorpay.com/m/fix-my-itch/) initiative
lists (Consumer Services category, itch score 68.3, verified on the live page
on 2026-12-15):

> Why do appliance technicians overcharge for parts and inspections?

That list is AI-curated from crowdsourced problems; inclusion is not proof of
market demand. This repo is one small take on one entry. It does not know what
a part should cost, and it does not accuse anyone. It puts the quoted price
next to the prices you found, so the difference is on paper instead of in your
head at the door.

## What exists already

A dated look at the landscape (2026-12-15): a web search that day surfaced
online spare-part sellers (Faritha, ApnaSpare, Spare Part Store, JP
Electronics, Protonix), complaint threads about overcharging on
consumercomplaints.in, Voxya and a Reddit thread, LG's service app, and a
Truecaller scam-checker post advising people to check part photos and prices
online before paying. By their titles these are shops, complaint forums, a
brand service app and advice posts. None of them was installed or tested for
this note, so this repo does not compare features. It makes no uniqueness
claim. It differs only in scope, as far as their descriptions go: free,
offline, one file, no account, no shop, and it records one visit's parts
against the prices the owner found, with the arithmetic done for them.

## Install

Python 3.9 or newer. No dependencies, nothing to install:

```
curl -O https://raw.githubusercontent.com/mehul82099/parts-book/main/parts_book.py
python3 parts_book.py --help
```

## Commands

Use `--file PATH` before the command to pick the store (default
`parts-book.json` in the current folder). The store is created by the first
command that writes.

| Command | What it does |
|---|---|
| `job NAME --device D --on D [--problem T]` | add a repair visit; the id is the name in lowercase with dashes |
| `quote JOB [--labour AMT] [--visit AMT]` | record the labour and visit charge quoted |
| `part JOB NAME --quoted AMT [--number PN]` | add a part the technician quoted; prints `p1`, `p2`, ... |
| `found PART --source S --price AMT --on D` | record a price you found for that part |
| `report [JOB] --as-of D [--above-percent N]` | compare quoted prices with what you found; read-only |

Rules, all explicit:

- Quoted total = labour + visit + every quoted part on that job.
- The cheapest price you found for a part is the lowest of your own entries
  dated on or before `--as-of`. Sources are whatever you typed; the tool never
  looks anything up.
- "Same job at the cheapest prices you found" adds labour and visit to the
  cheapest found price of each part that you priced. Parts with no price found
  are left out of that figure and counted separately.
- PART ABOVE SOURCES: the quoted price is more than `--above-percent` above the
  cheapest price you found (default 50). The percentage shown is against that
  cheapest price.
- NO PRICE FOUND: a part you have not priced anywhere yet, so there is nothing
  to compare.
- NO LABOUR QUOTED: the job has parts but no labour charge on record.
- Amounts are rupees with at most 2 decimals, kept as integer paise. Jobs and
  found prices carry dates; anything after `--as-of` is left out. The tool
  never reads the clock.

## A run

Quoted arguments are shown as typed in a shell; the output is verbatim from a
real run (error text goes to stderr and is shown after the command).

```
$ python3 parts_book.py job "Washing machine" --device "front-load washing machine" --on 2026-12-09 --problem "not draining, error E4"
job washing-machine: Washing machine (front-load washing machine) on 2026-12-09
$ python3 parts_book.py quote "Washing machine" --labour 800 --visit 200
job washing-machine: labour Rs 800.00, visit Rs 200.00
$ python3 parts_book.py part "Washing machine" "Drain pump" --quoted 2400 --number DC31-00111A
part p1 for washing-machine: Drain pump quoted at Rs 2400.00
$ python3 parts_book.py part "Washing machine" "Inlet valve" --quoted 900
part p2 for washing-machine: Inlet valve quoted at Rs 900.00
$ python3 parts_book.py found p1 --source "local spare shop" --price 1500 --on 2026-12-10
found f1: Drain pump at Rs 1500.00 on 2026-12-10
$ python3 parts_book.py found p1 --source "online listing" --price 1150 --on 2026-12-10
found f2: Drain pump at Rs 1150.00 on 2026-12-10
$ python3 parts_book.py found p2 --source "online listing" --price 520 --on 2026-12-10
found f3: Inlet valve at Rs 520.00 on 2026-12-10
$ python3 parts_book.py report --as-of 2026-12-11
parts-book report as of 2026-12-11
Only what you logged is counted. Prices you found are your own, not a market rate.

Washing machine (washing-machine), front-load washing machine on 2026-12-09
  problem: not draining, error E4
  quoted: labour Rs 800.00, visit Rs 200.00, parts 2, total Rs 4300.00
  same job at the cheapest prices you found: Rs 2670.00
  difference on the parts you priced elsewhere: Rs 1630.00
  p1 Drain pump: quoted Rs 2400.00, cheapest found Rs 1150.00 at online listing, Rs 1250.00 more (109% above)
    ! PART ABOVE SOURCES: 109% above the cheapest price you found
  p2 Inlet valve: quoted Rs 900.00, cheapest found Rs 520.00 at online listing, Rs 380.00 more (73% above)
    ! PART ABOVE SOURCES: 73% above the cheapest price you found
$ python3 parts_book.py found p9 --source "nowhere" --price 100 --on 2026-12-11
error: no part 'p9'
```

The last command exits with code 2.

## Limits

- It records what you type. It does not look up part numbers, check whether a
  found part is genuine or compatible, or know what a part should cost.
- A cheaper listing may be a used part, a copy, or the wrong variant. The tool
  cannot tell, and a flag is not evidence of cheating.
- Labour and visit charges are compared only as you entered them. It does not
  know local rates.
- The percentage is a plain markup against your cheapest found price. It says
  nothing about warranty, fitting or the risk of a part that fails.
- Amounts are in rupees, kept as integer paise. No GST, no invoices.
- Single user, one local file. No sync, no backups, no encryption. Device
  names, part numbers and sources are stored in plain text in the JSON file.
- Durability is limited to this: the store is written to a temp file and
  swapped in with an atomic replace, so a failed write leaves the old store in
  place. This is tested. Nothing more is claimed.

## Tests

```
python -m unittest -v
```

25 tests, standard library only, no clock or timezone dependence. CI runs on
ubuntu-24.04 and windows-latest with Python 3.9 and 3.13.

## License

MIT. See LICENSE.
