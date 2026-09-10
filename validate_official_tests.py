#!/usr/bin/env python3
"""Instructor tool: run each page's official tests against a reference solution.

The `Tests` block on an exercise page is the ground truth students copy into
their docstrings and that `check_submission.py` enforces. A wrong example there
blocks every student, so it must be verified against working code.

This script reads the `Tests` block straight out of `<exercise>.html`, then runs
it as a doctest file with `reference/<exercise>.py` imported, so the published
examples and the reference solution can never drift apart unnoticed.

    python3 validate_official_tests.py            # every page that has a solution
    python3 validate_official_tests.py promoters  # just these

Exit status is 0 when everything passes. `reference/` is not part of this
repository (it holds solutions); point at it with --reference if it lives
elsewhere.
"""

from __future__ import annotations

import argparse
import doctest
import glob
import html
import importlib.util
import io
import os
import re
import sys
from contextlib import redirect_stderr, redirect_stdout

TESTS_BLOCK = re.compile(
    r"<h2>\s*Tests\s*</h2>\s*<pre>(.*?)</pre\s*>", re.DOTALL | re.IGNORECASE
)


def extract_tests(page):
    """Return the doctest text in a page's Tests block, or None."""
    with open(page, encoding="utf-8") as handle:
        match = TESTS_BLOCK.search(handle.read().replace("\r\n", "\n"))
    if not match:
        return None
    text = html.unescape(re.sub(r"<[^>]+>", "", match.group(1)))
    # The block is indented for display; doctest wants the >>> at column 0.
    lines = [line.rstrip() for line in text.split("\n")]
    indents = [
        len(line) - len(line.lstrip()) for line in lines if line.strip().startswith(">>>")
    ]
    if not indents:
        return None
    shift = min(indents)
    dedented = [line[shift:] if len(line) > shift else line.lstrip() for line in lines]
    return "\n".join(dedented).strip("\n") + "\n"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("exercises", nargs="*", help="exercise names (default: all)")
    parser.add_argument(
        "--reference",
        default="reference",
        help="folder holding <exercise>.py solutions (default: reference)",
    )
    args = parser.parse_args(argv)

    root = os.path.dirname(os.path.abspath(__file__))
    names = args.exercises or sorted(
        os.path.basename(p)[:-5]
        for p in glob.glob(os.path.join(root, "*.html"))
        if os.path.basename(p) not in {"index.html", "submission_check.html"}
    )

    checked = failed = skipped_no_tests = skipped_no_solution = 0
    problems = []

    for name in names:
        page = os.path.join(root, f"{name}.html")
        solution = os.path.join(root, args.reference, f"{name}.py")
        if not os.path.exists(page):
            problems.append((name, "no such page"))
            failed += 1
            continue
        tests = extract_tests(page)
        if tests is None:
            skipped_no_tests += 1
            continue
        if not os.path.exists(solution):
            skipped_no_solution += 1
            continue

        # Data files are opened by bare name, so run from the repo root.
        os.chdir(root)
        try:
            module = load_module(solution, f"reference_{name}")
        except Exception as exc:  # noqa: BLE001 - report, do not crash the sweep
            problems.append((name, f"reference solution failed to import: {exc!r}"))
            failed += 1
            continue

        captured = io.StringIO()
        runner = doctest.DocTestRunner(verbose=False)
        parser_ = doctest.DocTestParser()
        test = parser_.get_doctest(tests, dict(vars(module)), name, page, 0)
        with redirect_stdout(captured), redirect_stderr(captured):
            runner.run(test)
        checked += 1
        if runner.failures:
            failed += 1
            problems.append((name, captured.getvalue().rstrip()))
        else:
            print(f"  ok    {name}  ({test.examples.__len__()} examples)")

    for name, detail in problems:
        print(f"\n  FAIL  {name}\n{detail}")

    print()
    print(f"{checked} page(s) validated, {failed} failing")
    if skipped_no_tests:
        print(f"{skipped_no_tests} page(s) have no Tests block yet")
    if skipped_no_solution:
        print(f"{skipped_no_solution} page(s) have tests but no reference solution")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
