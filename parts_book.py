#!/usr/bin/env python3
"""parts-book: what a repair technician quoted for parts, against the prices you found.

A washing machine repair comes with a labour charge, a visit charge and a list
of parts at the technician's prices. This keeps the quote, the prices you found
for the same parts elsewhere, and shows the markup on each part and on the
whole job, with a flag when a part is priced far above the cheapest source you
found yourself.

Zero dependencies, Python 3.9+. Data is one JSON file, replaced atomically.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

DEFAULT_FILE = "parts-book.json"


class BookError(Exception):
    pass


def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise BookError("bad date %r, use YYYY-MM-DD" % text)


def parse_amount(text):
    """Rupee amount to integer paise. Rejects negatives and >2 decimals."""
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad amount %r" % text)
    if not value.is_finite() or value < 0:
        raise BookError("amount must be zero or more: %r" % text)
    paise = value * 100
    if paise != paise.to_integral_value():
        raise BookError("amount has more than 2 decimals: %r" % text)
    return int(paise)


def parse_percent(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise BookError("bad percent %r" % text)
    if not value.is_finite() or value < 0:
        raise BookError("percent must be zero or more")
    if value != value.quantize(Decimal("0.01")):
        raise BookError("percent has more than 2 decimals")
    return value


def fmt_amount(paise):
    sign = "-" if paise < 0 else ""
    paise = abs(paise)
    return "Rs %s%d.%02d" % (sign, paise // 100, paise % 100)


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    if not s:
        raise BookError("name needs letters or digits")
    return s


def load(path):
    if not os.path.exists(path):
        return {"jobs": {}, "parts": [], "found": [], "next_part": 1, "next_found": 1}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        raise BookError("cannot read %s: %s" % (path, exc))
    for key in ("jobs", "parts", "found", "next_part", "next_found"):
        if key not in data:
            raise BookError("%s is not a parts-book file" % path)
    return data


def save(path, data):
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".parts-book-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def find_job(data, name):
    key = slug(name)
    if key not in data["jobs"]:
        raise BookError("no job %r, add it first" % name)
    return key


def find_part(data, part_id):
    for part in data["parts"]:
        if part["id"] == part_id:
            return part
    raise BookError("no part %r" % part_id)


def cmd_job(data, args):
    key = slug(args.name)
    if key in data["jobs"]:
        raise BookError("job %r already exists" % key)
    data["jobs"][key] = {
        "name": args.name,
        "device": args.device,
        "date": parse_date(args.on).isoformat(),
        "problem": args.problem or "",
        "labour": None,
        "visit": None,
    }
    print("job %s: %s (%s) on %s" % (key, args.name, args.device, data["jobs"][key]["date"]))


def cmd_quote(data, args):
    key = find_job(data, args.job)
    job = data["jobs"][key]
    if args.labour is not None:
        job["labour"] = parse_amount(args.labour)
    if args.visit is not None:
        job["visit"] = parse_amount(args.visit)
    print("job %s: labour %s, visit %s"
          % (key, fmt_amount(job["labour"] or 0), fmt_amount(job["visit"] or 0)))


def cmd_part(data, args):
    key = find_job(data, args.job)
    quoted = parse_amount(args.quoted)
    part_id = "p%d" % data["next_part"]
    data["next_part"] += 1
    data["parts"].append({
        "id": part_id,
        "job": key,
        "name": args.name,
        "number": args.number or "",
        "quoted": quoted,
    })
    print("part %s for %s: %s quoted at %s" % (part_id, key, args.name, fmt_amount(quoted)))


def cmd_found(data, args):
    part = find_part(data, args.part)
    price = parse_amount(args.price)
    found_id = "f%d" % data["next_found"]
    data["next_found"] += 1
    data["found"].append({
        "id": found_id,
        "part": part["id"],
        "source": args.source,
        "price": price,
        "date": parse_date(args.on).isoformat(),
    })
    print("found %s: %s at %s on %s" % (found_id, part["name"], fmt_amount(price),
                                        data["found"][-1]["date"]))


def cheapest_for(data, part_id, as_of):
    prices = [f for f in data["found"]
              if f["part"] == part_id and parse_date(f["date"]) <= as_of]
    if not prices:
        return None
    return min(prices, key=lambda f: (f["price"], f["date"]))


def percent_above(quoted, cheapest):
    if cheapest <= 0:
        return None
    return (Decimal(quoted) - Decimal(cheapest)) * 100 / Decimal(cheapest)


def cmd_report(data, args):
    as_of = parse_date(args.as_of)
    above = parse_percent(args.above_percent) if args.above_percent is not None else Decimal(50)
    keys = sorted(data["jobs"])
    if args.job:
        keys = [find_job(data, args.job)]
    print("parts-book report as of %s" % as_of.isoformat())
    print("Only what you logged is counted. Prices you found are your own, not a market rate.")
    if not keys:
        print("no jobs yet")
        return
    for key in keys:
        job = data["jobs"][key]
        if parse_date(job["date"]) > as_of:
            continue
        parts = [p for p in data["parts"] if p["job"] == key]
        labour = job["labour"] or 0
        visit = job["visit"] or 0
        quoted_total = labour + visit + sum(p["quoted"] for p in parts)
        compared = []
        unknown = []
        for part in parts:
            cheap = cheapest_for(data, part["id"], as_of)
            if cheap is None:
                unknown.append(part)
            else:
                compared.append((part, cheap))
        matched_total = labour + visit + sum(cheap["price"] for part, cheap in compared)
        print("")
        print("%s (%s), %s on %s" % (job["name"], key, job["device"], job["date"]))
        if job["problem"]:
            print("  problem: %s" % job["problem"])
        print("  quoted: labour %s, visit %s, parts %d, total %s"
              % (fmt_amount(labour), fmt_amount(visit), len(parts), fmt_amount(quoted_total)))
        if compared:
            print("  same job at the cheapest prices you found: %s" % fmt_amount(matched_total))
            print("  difference on the parts you priced elsewhere: %s"
                  % fmt_amount(quoted_total - matched_total))
        if job["labour"] is None:
            print("  ! NO LABOUR QUOTED: only the parts are on record")
        for part, cheap in sorted(compared, key=lambda item: -(item[0]["quoted"] - item[1]["price"])):
            diff = part["quoted"] - cheap["price"]
            pct = percent_above(part["quoted"], cheap["price"])
            line = "  %s %s: quoted %s, cheapest found %s at %s" % (
                part["id"], part["name"], fmt_amount(part["quoted"]),
                fmt_amount(cheap["price"]), cheap["source"])
            if diff > 0:
                line += ", %s more" % fmt_amount(diff)
                if pct is not None:
                    line += " (%d%% above)" % int(pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            print(line)
            if diff > 0 and pct is not None and pct > above:
                print("    ! PART ABOVE SOURCES: %d%% above the cheapest price you found"
                      % int(pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
        for part in unknown:
            print("  %s %s: quoted %s, no price found yet"
                  % (part["id"], part["name"], fmt_amount(part["quoted"])))
            print("    ! NO PRICE FOUND: nothing to compare this part with")


def build_parser():
    p = argparse.ArgumentParser(prog="parts_book.py",
                                description="Compare a repair technician's part prices with prices you found.")
    p.add_argument("--file", default=DEFAULT_FILE, help="data file (default %s)" % DEFAULT_FILE)
    sub = p.add_subparsers(dest="command", required=True)

    j = sub.add_parser("job", help="add a repair visit")
    j.add_argument("name")
    j.add_argument("--device", required=True, help="what is being repaired")
    j.add_argument("--on", required=True, help="date of the visit YYYY-MM-DD")
    j.add_argument("--problem")

    q = sub.add_parser("quote", help="record the labour and visit charge quoted")
    q.add_argument("job")
    q.add_argument("--labour")
    q.add_argument("--visit")

    pt = sub.add_parser("part", help="add a part the technician quoted")
    pt.add_argument("job")
    pt.add_argument("name")
    pt.add_argument("--quoted", required=True, help="the price the technician quoted")
    pt.add_argument("--number", help="part number, if given")

    f = sub.add_parser("found", help="record a price you found for a part")
    f.add_argument("part")
    f.add_argument("--source", required=True, help="where you found it")
    f.add_argument("--price", required=True)
    f.add_argument("--on", required=True, help="date you saw it YYYY-MM-DD")

    r = sub.add_parser("report", help="compare quoted part prices with what you found")
    r.add_argument("job", nargs="?")
    r.add_argument("--as-of", required=True, help="date YYYY-MM-DD")
    r.add_argument("--above-percent", help="flag a part this percent above the cheapest found (default 50)")
    return p


HANDLERS = {
    "job": cmd_job,
    "quote": cmd_quote,
    "part": cmd_part,
    "found": cmd_found,
    "report": cmd_report,
}


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        data = load(args.file)
        HANDLERS[args.command](data, args)
        if args.command in ("job", "quote", "part", "found"):
            save(args.file, data)
    except BookError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
