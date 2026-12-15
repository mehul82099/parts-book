import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

import parts_book as pb


def run(path, *argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = pb.main(["--file", path] + list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "book.json")

    def r(self, *argv):
        return run(self.path, *argv)


class Parsing(unittest.TestCase):
    def test_amount(self):
        self.assertEqual(pb.parse_amount("2400"), 240000)
        self.assertEqual(pb.fmt_amount(240000), "Rs 2400.00")

    def test_amount_rejects(self):
        for bad in ("-1", "abc", "1.234", "NaN"):
            with self.assertRaises(pb.BookError):
                pb.parse_amount(bad)

    def test_percent(self):
        self.assertEqual(str(pb.parse_percent("12.5")), "12.5")
        for bad in ("-1", "abc", "1.234"):
            with self.assertRaises(pb.BookError):
                pb.parse_percent(bad)

    def test_percent_above(self):
        self.assertEqual(int(pb.percent_above(2400, 1200)), 100)
        self.assertEqual(int(pb.percent_above(1200, 1200)), 0)
        self.assertIsNone(pb.percent_above(100, 0))

    def test_slug(self):
        self.assertEqual(pb.slug("Washing Machine (front load)"), "washing-machine-front-load")


class Jobs(Base):
    def test_add_job(self):
        code, out, _ = self.r("job", "Kitchen repair", "--device", "washing machine",
                              "--on", "2026-12-10")
        self.assertEqual(code, 0)
        self.assertIn("job kitchen-repair: Kitchen repair (washing machine) on 2026-12-10", out)

    def test_duplicate_job(self):
        self.r("job", "Kitchen repair", "--device", "washing machine", "--on", "2026-12-10")
        code, _, err = self.r("job", "kitchen repair", "--device", "x", "--on", "2026-12-11")
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)

    def test_quote_on_unknown_job(self):
        code, _, err = self.r("quote", "ghost", "--labour", "500")
        self.assertEqual(code, 2)
        self.assertIn("add it first", err)

    def test_quote_sets_amounts(self):
        self.r("job", "J", "--device", "fridge", "--on", "2026-12-10")
        code, out, _ = self.r("quote", "J", "--labour", "800", "--visit", "200")
        self.assertEqual(code, 0)
        self.assertIn("labour Rs 800.00, visit Rs 200.00", out)


class Parts(Base):
    def setUp(self):
        super().setUp()
        self.r("job", "J", "--device", "washing machine", "--on", "2026-12-10")

    def test_part_ids(self):
        _, out1, _ = self.r("part", "J", "Drain pump", "--quoted", "2400", "--number", "DC31-00111A")
        _, out2, _ = self.r("part", "J", "Inlet valve", "--quoted", "900")
        self.assertIn("part p1 for j: Drain pump quoted at Rs 2400.00", out1)
        self.assertIn("part p2 for j: Inlet valve quoted at Rs 900.00", out2)

    def test_found_unknown_part(self):
        code, _, err = self.r("found", "p9", "--source", "shop", "--price", "100", "--on", "2026-12-11")
        self.assertEqual(code, 2)
        self.assertIn("no part", err)

    def test_found_recorded(self):
        self.r("part", "J", "Drain pump", "--quoted", "2400")
        code, out, _ = self.r("found", "p1", "--source", "local shop", "--price", "1200",
                              "--on", "2026-12-11")
        self.assertEqual(code, 0)
        self.assertIn("found f1: Drain pump at Rs 1200.00 on 2026-12-11", out)


class Report(Base):
    def setUp(self):
        super().setUp()
        self.r("job", "Kitchen repair", "--device", "washing machine", "--on", "2026-12-10",
               "--problem", "not draining")
        self.r("quote", "Kitchen repair", "--labour", "800", "--visit", "200")
        self.r("part", "Kitchen repair", "Drain pump", "--quoted", "2400")
        self.r("part", "Kitchen repair", "Inlet valve", "--quoted", "900")
        self.r("found", "p1", "--source", "local shop", "--price", "1500", "--on", "2026-12-11")
        self.r("found", "p1", "--source", "online", "--price", "1200", "--on", "2026-12-11")

    def test_totals_and_markup(self):
        code, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("quoted: labour Rs 800.00, visit Rs 200.00, parts 2, total Rs 4300.00", out)
        self.assertIn("same job at the cheapest prices you found: Rs 2200.00", out)
        self.assertIn("difference on the parts you priced elsewhere: Rs 2100.00", out)
        self.assertIn("p1 Drain pump: quoted Rs 2400.00, cheapest found Rs 1200.00 at online, "
                      "Rs 1200.00 more (100% above)", out)
        self.assertIn("! PART ABOVE SOURCES: 100% above the cheapest price you found", out)

    def test_no_price_found(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-12")
        self.assertIn("p2 Inlet valve: quoted Rs 900.00, no price found yet", out)
        self.assertIn("! NO PRICE FOUND: nothing to compare this part with", out)

    def test_threshold(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-12", "--above-percent", "150")
        self.assertNotIn("PART ABOVE SOURCES", out)

    def test_as_of_excludes_later_found(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-10")
        self.assertIn("p1 Drain pump: quoted Rs 2400.00, no price found yet", out)
        self.assertNotIn("cheapest found", out)

    def test_job_after_as_of_skipped(self):
        _, out, _ = self.r("report", "--as-of", "2026-12-01")
        self.assertNotIn("Kitchen repair", out)

    def test_no_labour_flag(self):
        self.r("job", "Loose job", "--device", "microwave", "--on", "2026-12-10")
        _, out, _ = self.r("report", "Loose job", "--as-of", "2026-12-12")
        self.assertIn("! NO LABOUR QUOTED: only the parts are on record", out)

    def test_empty_book(self):
        empty = os.path.join(self.dir.name, "empty.json")
        code, out, _ = run(empty, "report", "--as-of", "2026-12-12")
        self.assertEqual(code, 0)
        self.assertIn("no jobs yet", out)
        self.assertFalse(os.path.exists(empty))

    def test_report_is_read_only(self):
        with open(self.path, "rb") as fh:
            before = fh.read()
        self.r("report", "--as-of", "2026-12-12")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_unknown_job_filter(self):
        code, _, err = self.r("report", "ghost", "--as-of", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("add it first", err)


class Durability(Base):
    def test_failed_write_keeps_old_file(self):
        self.r("job", "J", "--device", "fridge", "--on", "2026-12-10")
        with open(self.path, "rb") as fh:
            before = fh.read()
        with mock.patch("os.replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                run(self.path, "job", "K", "--device", "fridge", "--on", "2026-12-10")
        with open(self.path, "rb") as fh:
            self.assertEqual(fh.read(), before)
        leftovers = [n for n in os.listdir(self.dir.name) if n.startswith(".parts-book-")]
        self.assertEqual(leftovers, [])

    def test_corrupt_file(self):
        with open(self.path, "w") as fh:
            fh.write("{not json")
        code, _, err = self.r("report", "--as-of", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err)

    def test_store_shape(self):
        self.r("job", "J", "--device", "fridge", "--on", "2026-12-10")
        self.r("part", "J", "Pump", "--quoted", "2400")
        with open(self.path) as fh:
            data = json.load(fh)
        self.assertEqual(data["parts"][0]["quoted"], 240000)
        self.assertEqual(data["next_part"], 2)

    def test_missing_required_arg_exit_2(self):
        self.assertEqual(self.r("part", "J", "Pump")[0], 2)


if __name__ == "__main__":
    unittest.main()
