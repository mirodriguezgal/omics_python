#!/usr/bin/env python3
"""Pre-submission check for the omics_python course.

Save this file in the folder holding the files you are about to upload to
Moodle, and run it there. It checks that your submission has the right files,
the right structure, and that your doctests actually pass -- then prints
READY TO SUBMIT or NOT READY.

    In a Jupyter notebook cell:   %run check_submission.py --task 2
    In a terminal:                python check_submission.py --task 2
    In VS Code / Spyder:          press Run, then type the task number

Step-by-step instructions for Windows, macOS and Linux:
https://mirodriguezgal.github.io/omics_python/submission_check.html

Only the standard library is required. Biopython is needed for a few
exercises; the script says so plainly instead of showing a traceback, and
asks you to install it -- its doctests cannot be checked without it.

Exercise statements and their official tests:
https://mirodriguezgal.github.io/omics_python/
"""

from __future__ import annotations

import argparse
import ast
import builtins
import hashlib
import json
import os
import re
import subprocess
import sys
import textwrap

VERSION = "1.0"

# --------------------------------------------------------------------------
# What each Moodle task accepts.
#
# Keep this in sync with the Moodle assignment descriptions: if a week's
# options change, edit here and there together.
#
#   required  -- exercises that must be present
#   choose    -- groups of interchangeable exercises; pick `choose_n` groups,
#                one file from each
# --------------------------------------------------------------------------
TASKS = {
    "1": {
        "title": "Task 1",
        "required": ["dipeptides"],
        "choose": [],
        "choose_n": 0,
    },
    "2": {
        "title": "Task 2",
        "required": [],
        "choose": [
            ["gc_content_cds"],
            ["count_matches"],
            ["count_repeated"],
            ["amino_3to1"],
            ["dna_rna_protein"],
            ["complementary"],
            ["palindromes"],
        ],
        "choose_n": 2,
    },
    "3": {
        "title": "Task 3",
        "required": ["promoters"],
        "choose": [["frames"], ["rna_to_prot"], ["overlaps"]],
        "choose_n": 1,
    },
    "4": {
        "title": "Task 4",
        "required": [],
        "choose": [
            ["exp_freq"],
            ["score_seqs", "score_seqs_gap", "score_seqs_substmat"],
            ["kmers"],
            ["indexing"],
        ],
        "choose_n": 2,
    },
}

# Miguel numbers the tasks 2.1 - 2.4 on the slides; accept both spellings.
TASK_ALIASES = {"2.1": "1", "2.2": "2", "2.3": "3", "2.4": "4"}

# Exercises whose official tests read a data file. The file must sit next to
# the submitted .py, because the tests open it by a bare relative name.
EXERCISE_DATA = {
    "promoters": ["sequence.fasta"],
    "rna_to_prot": ["gencode.txt"],
    "gc_content_cds": ["brca1_cds.dna"],
}

# Exercises that cannot run without Biopython.
NEEDS_BIOPYTHON = {"exp_freq", "score_seqs_substmat"}

DOCTEST_TIMEOUT = 60  # seconds per file

# --------------------------------------------------------------------------
# Small reporting helpers
# --------------------------------------------------------------------------

OK, FAIL, WARN, INFO = "ok", "FAIL", "warn", "info"
_MARK = {OK: "  [ok]  ", FAIL: "  [FAIL]", WARN: "  [warn]", INFO: "  [info]"}


class Report:
    """Collects check results for one file (or for the submission as a whole)."""

    def __init__(self, heading):
        self.heading = heading
        self.entries = []

    def add(self, level, message, detail=None):
        self.entries.append((level, message, detail))

    def failed(self):
        return any(level == FAIL for level, _, _ in self.entries)

    def print(self):
        print(self.heading)
        for level, message, detail in self.entries:
            print(f"{_MARK[level]} {message}")
            if detail:
                print(textwrap.indent(detail.rstrip("\n"), "         | "))
        print()


# --------------------------------------------------------------------------
# Task requirements
# --------------------------------------------------------------------------


def resolve_task(raw):
    key = TASK_ALIASES.get(str(raw).strip(), str(raw).strip())
    if key not in TASKS:
        valid = ", ".join(sorted(TASKS)) + " (or 2.1 - 2.4)"
        sys.exit(f"error: unknown task {raw!r}. Valid tasks: {valid}")
    return key


def allowed_exercises(task):
    spec = TASKS[task]
    names = set(spec["required"])
    for group in spec["choose"]:
        names.update(group)
    return names


def describe_task(task):
    spec = TASKS[task]
    lines = [f"{spec['title']} expects:"]
    for name in spec["required"]:
        lines.append(f"  - {name} (mandatory)")
    if spec["choose_n"]:
        lines.append(f"  - exactly {spec['choose_n']} of:")
        for group in spec["choose"]:
            if len(group) == 1:
                lines.append(f"      {group[0]}")
            else:
                lines.append(f"      {group[0]} (or {', '.join(group[1:])})")
    lines.append("")
    lines.append("Each file must be named  <Surname>_<exercise>.py")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Discovering the submitted files
# --------------------------------------------------------------------------


def split_filename(stem, known):
    """Return (surname, exercise) for a stem like 'Rodriguez_gc_content_cds'.

    Exercise names contain underscores, so the name is matched as a suffix
    rather than by splitting on the first underscore.
    """
    for exercise in sorted(known, key=len, reverse=True):
        suffix = "_" + exercise
        if stem.endswith(suffix) and len(stem) > len(suffix):
            return stem[: -len(suffix)], exercise
    return None, None


def collect_python_files(folder):
    files = []
    for entry in sorted(os.listdir(folder)):
        if entry.endswith(".py") and entry != os.path.basename(__file__):
            files.append(os.path.join(folder, entry))
    return files


def imported_names(path):
    """Top-level module names a file imports, wherever the import statement is.

    A file that does not parse imports nothing here; check_structure reports
    the syntax error on its own.
    """
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        source = handle.read()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names


def find_helpers(submitted, others):
    """Split `others` into helper modules and strays.

    An exercise page may ask to re-use a function from an earlier exercise
    (promoters re-uses rev_compl() from complementary), and the natural way is
    `from Surname_complementary import rev_compl`. Such a file is not one of
    this task's exercises, but the submission cannot run without it, so it is
    accepted as a helper. A helper may import a further helper.

    Returns (helpers, strays): helpers maps each helper path to the name of
    a file that imports it.
    """
    by_stem = {os.path.basename(path)[:-3]: path for path in others}
    helpers = {}
    queue = list(submitted)
    while queue:
        importer = queue.pop()
        for name in imported_names(importer):
            path = by_stem.get(name)
            if path and path not in helpers:
                helpers[path] = os.path.basename(importer)
                queue.append(path)
    strays = [path for path in others if path not in helpers]
    return helpers, strays


def check_selection(task, found, unknown, report):
    """Verify the set of exercises matches what the task asks for."""
    spec = TASKS[task]
    chosen = set(found)

    for name in unknown:
        report.add(
            FAIL,
            f"{name} is not a valid file name for {spec['title']}",
            "Name each file <Surname>_<exercise>.py, using an exercise this "
            "task accepts.\nRun with --list to see the accepted exercises.\n"
            "A file from another exercise is accepted only if one of your "
            "files imports it\n(e.g. from Surname_complementary import "
            "rev_compl); otherwise remove it from the folder.",
        )

    for name in spec["required"]:
        if name in chosen:
            report.add(OK, f"{name} is present (mandatory)")
        else:
            report.add(FAIL, f"{name} is missing and is mandatory for this task")

    optional = chosen - set(spec["required"])
    if spec["choose_n"]:
        groups_used = []
        stray = set(optional)
        for group in spec["choose"]:
            picked = sorted(stray.intersection(group))
            if picked:
                groups_used.append(picked)
                stray.difference_update(picked)
        for picked in groups_used:
            if len(picked) > 1:
                report.add(
                    FAIL,
                    f"{' and '.join(picked)} are variants of the same choice; "
                    "submit only one of them",
                )
        for name in sorted(stray):
            report.add(FAIL, f"{name} is not among this task's options")

        n = len(groups_used)
        if n == spec["choose_n"]:
            report.add(
                OK,
                f"{n} of the optional exercises chosen "
                f"({', '.join(sorted(optional))})",
            )
        elif n < spec["choose_n"]:
            report.add(
                FAIL,
                f"only {n} optional exercise(s) chosen, {spec['choose_n']} required",
            )
        else:
            report.add(
                FAIL,
                f"{n} optional exercises chosen, but only {spec['choose_n']} allowed",
            )
    elif optional:
        report.add(
            FAIL,
            f"{spec['title']} takes no optional exercises, but found: "
            f"{', '.join(sorted(optional))}",
        )


def check_surnames(surnames, report):
    unique = sorted(set(surnames))
    if len(unique) > 1:
        report.add(
            WARN,
            f"the files use different surnames: {', '.join(unique)}",
            "If these are all your files, use the same surname in every name.",
        )
    elif unique:
        report.add(OK, f"all files use the surname {unique[0]!r}")


def check_lookalikes(folder, report):
    """Warn about files that look like a submission but will not be checked."""
    entries = sorted(os.listdir(folder))
    hidden_txt = [f for f in entries if f.lower().endswith(".py.txt")]
    if hidden_txt:
        report.add(
            WARN,
            f"file(s) ending in .py.txt: {', '.join(hidden_txt)}",
            "These are text files, not Python files, so they are not checked.\n"
            "Your computer is probably hiding file extensions. Rename them so the "
            "name ends in .py\n(see 'File names' on the instructions page).",
        )
    notebooks = [f for f in entries if f.lower().endswith(".ipynb")]
    if notebooks:
        report.add(
            WARN,
            f"notebook(s) in this folder are not checked: {', '.join(notebooks)}",
            "Only .py files are checked and graded. If you solved an exercise in "
            "a notebook,\ncopy your functions into a .py file (in JupyterLab: "
            "File > New > Python File).\nIf you used the notebook only to run "
            "this check, do not upload it.",
        )


def check_commentary(folder, report):
    pdfs = [f for f in os.listdir(folder) if f.lower().endswith(".pdf")]
    if pdfs:
        report.add(OK, f"commentary PDF found ({', '.join(sorted(pdfs))})")
    else:
        report.add(
            WARN,
            "no .pdf found in this folder",
            "Moodle also asks for a PDF with your commentary. This check does "
            "not look inside it;\nmake sure you upload it too.",
        )


# --------------------------------------------------------------------------
# Static structure checks (no student code is executed here)
# --------------------------------------------------------------------------


def is_main_guard(node):
    """True for `if __name__ == "__main__":`."""
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if not isinstance(test, ast.Compare) or len(test.comparators) != 1:
        return False
    left, right = test.left, test.comparators[0]
    names = set()
    for side in (left, right):
        if isinstance(side, ast.Name):
            names.add(side.id)
        elif isinstance(side, ast.Constant):
            names.add(side.value)
    return {"__name__", "__main__"} <= names


def has_call(node):
    return any(isinstance(child, ast.Call) for child in ast.walk(node))


def toplevel_offenders(tree):
    """Top-level statements that would run on import.

    Imports, definitions, constant assignments, the module docstring and the
    __main__ guard are fine. Anything else -- a bare print(), a loop, an
    input() -- runs the moment the grader imports the file, so it is a
    structural error.
    """
    offenders = []
    for node in tree.body:
        if isinstance(
            node,
            (
                ast.Import,
                ast.ImportFrom,
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef,
                ast.Pass,
            ),
        ):
            continue
        if is_main_guard(node):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue  # module docstring
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if node.value is None or not has_call(node.value):
                continue  # a plain constant such as  seq = "ACGT"
        offenders.append(node)
    return offenders


def iter_functions(tree):
    """Every function in the module, including methods, with a display name."""
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node.name, node
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield f"{node.name}.{child.name}", child


def plural(n, singular, suffix="s"):
    return f"{n} {singular}{'' if n == 1 else suffix}"


def check_structure(path, source, report):
    """Parse the file and check the shape the submission rules ask for.

    Returns (runnable, has_doctests): whether it is sound enough to import,
    and whether any docstring declares doctests -- so that a file with no
    doctests at all is not reported twice.
    """
    try:
        tree = ast.parse(source, filename=os.path.basename(path))
    except SyntaxError as exc:
        report.add(
            FAIL,
            f"the file does not compile: {exc.msg} (line {exc.lineno})",
            "Fix the syntax error before anything else -- nothing else can be "
            "checked until Python can read the file.",
        )
        return False, False
    report.add(OK, "the file compiles")

    offenders = toplevel_offenders(tree)
    if offenders:
        lines = ", ".join(str(node.lineno) for node in offenders)
        report.add(
            FAIL,
            f"code outside any function runs on import (line(s) {lines})",
            'All testable code must live in functions. Move loose statements '
            "into a function,\nor under a guard:\n\n"
            '    if __name__ == "__main__":\n'
            "        print(my_function(...))",
        )
    else:
        report.add(OK, "no code runs on import")

    functions = list(iter_functions(tree))
    if not functions:
        report.add(
            FAIL,
            "the file defines no function",
            "Solve the exercise as a function that returns its result, so the "
            "doctests have\nsomething to compare against.",
        )
        return False, False
    report.add(
        OK,
        f"{plural(len(functions), 'function')} defined: "
        f"{', '.join(name for name, _ in functions)}",
    )

    undocumented = [name for name, node in functions if not ast.get_docstring(node)]
    if undocumented:
        report.add(
            FAIL,
            f"no docstring on: {', '.join(undocumented)}",
            "Every function needs a docstring describing what it does.",
        )
    else:
        report.add(OK, "every function has a docstring")

    with_doctests = [
        name for name, node in functions if ">>>" in (ast.get_docstring(node) or "")
    ]
    if with_doctests:
        report.add(
            OK, f"doctests found in: {', '.join(with_doctests)}"
        )
    else:
        report.add(
            FAIL,
            "no docstring contains doctests",
            "Copy the Official tests block from the exercise page into your "
            "docstring, e.g.\n\n"
            "    def my_function(seq):\n"
            '        """One line saying what it does.\n\n'
            "        >>> my_function('ACGT')\n"
            "        'expected result'\n"
            '        """\n',
        )
    return True, bool(with_doctests)


def check_data_files(folder, exercise, report):
    missing = [
        name
        for name in EXERCISE_DATA.get(exercise, [])
        if not os.path.exists(os.path.join(folder, name))
    ]
    if missing:
        report.add(
            WARN,
            f"data file(s) not in this folder: {', '.join(missing)}",
            "The official tests open them by name, so they must sit next to "
            "your .py file.\nDownload them from "
            "https://mirodriguezgal.github.io/omics_python/",
        )


# --------------------------------------------------------------------------
# Running the student's doctests, in a separate process
# --------------------------------------------------------------------------

# Executed as `python3 -c RUNNER <path> <modname> [reference_tests]`. It runs
# in a child process so that a crash, a hang or an exit() in the submitted
# file cannot take this script down with it.
RUNNER = r'''
import doctest, importlib.util, io, json, sys, traceback
from contextlib import redirect_stdout, redirect_stderr

path, modname = sys.argv[1], sys.argv[2]
reffile = sys.argv[3] if len(sys.argv) > 3 else None
result = {"phase": "import"}
buffer = io.StringIO()
try:
    spec = importlib.util.spec_from_file_location(modname, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[modname] = module
    with redirect_stdout(buffer), redirect_stderr(buffer):
        spec.loader.exec_module(module)
except BaseException:
    result["error"] = traceback.format_exc()
    result["output"] = buffer.getvalue()
    print(json.dumps(result))
    raise SystemExit(0)

result["phase"] = "doctest"
report = io.StringIO()
try:
    with redirect_stdout(report), redirect_stderr(report):
        own = doctest.testmod(module, verbose=False, report=True)
    result["attempted"] = own.attempted
    result["failed"] = own.failed
except BaseException:
    result["error"] = traceback.format_exc()
result["output"] = report.getvalue()

if reffile:
    official = io.StringIO()
    try:
        with redirect_stdout(official), redirect_stderr(official):
            res = doctest.testfile(
                reffile, module_relative=False, globs=vars(module),
                verbose=False, report=True,
            )
        result["official_attempted"] = res.attempted
        result["official_failed"] = res.failed
    except BaseException:
        result["official_error"] = traceback.format_exc()
    result["official_output"] = official.getvalue()

print(json.dumps(result))
'''


def biopython_hint(traceback_text):
    if "No module named 'Bio'" in traceback_text:
        return (
            "This exercise needs Biopython, which is not installed. Install it, "
            "then run the check again:\n\n"
            "    in a Jupyter notebook cell:   %pip install biopython\n"
            "    in Anaconda Prompt/Terminal:  conda install biopython\n"
        )
    return None


def run_doctests(folder, path, exercise, report, expect_doctests=True):
    """Import the file and run its doctests in a child process.

    exercise is None for a helper module: its own doctests run, but no
    official tests, since it is not graded as an exercise of this task.
    """
    if exercise is None:
        # Import it under its own name, as the files that use it do.
        modname, reference = os.path.basename(path)[:-3], None
    else:
        modname = f"submission_{exercise}"
        reference = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "reference_tests",
            f"{exercise}.txt",
        )
    command = [sys.executable, "-c", RUNNER, os.path.abspath(path), modname]
    if reference and os.path.exists(reference):
        command.append(reference)

    try:
        completed = subprocess.run(
            command,
            cwd=folder,  # so that open("sequence.fasta") finds the data file
            stdin=subprocess.DEVNULL,  # input() raises instead of hanging
            capture_output=True,
            text=True,
            timeout=DOCTEST_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        report.add(
            FAIL,
            f"the file was still running after {DOCTEST_TIMEOUT} seconds",
            "This usually means an endless loop, or a call to input() that "
            "waits for typing.\nRead input under the __main__ guard, never "
            "inside a function you doctest.",
        )
        return

    payload = None
    for line in reversed(completed.stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    if payload is None:
        report.add(
            FAIL,
            "the file could not be checked",
            (completed.stdout + completed.stderr).strip() or "no output",
        )
        return

    if payload.get("phase") == "import" and payload.get("error"):
        hint = biopython_hint(payload["error"])
        if hint and exercise in NEEDS_BIOPYTHON:
            # Blocking: without Biopython the doctests never run, so nothing
            # here shows whether the submitted code works.
            report.add(
                FAIL,
                "Biopython is not installed, so this file could not be run",
                hint,
            )
        else:
            report.add(
                FAIL,
                "the file crashed while being imported",
                (hint or "") + payload["error"],
            )
        return

    if payload.get("error"):
        report.add(FAIL, "the doctests could not be run", payload["error"])
        return

    attempted, failed = payload.get("attempted", 0), payload.get("failed", 0)
    if attempted == 0:
        if expect_doctests:
            # The static pass saw ">>>" but doctest ran nothing, so the block
            # is there but malformed.
            report.add(
                FAIL,
                "the doctests were not recognised",
                "A >>> line is present but doctest ran nothing. Check the "
                "indentation of the\nexpected output, and that the docstring "
                "is the first thing inside the function.",
            )
    elif failed:
        report.add(
            FAIL,
            f"{failed} of {plural(attempted, 'doctest')} failed",
            payload.get("output", ""),
        )
    else:
        report.add(OK, f"{plural(attempted, 'doctest')} passed")

    if "official_failed" in payload:
        if payload["official_failed"]:
            report.add(
                FAIL,
                f"{payload['official_failed']} of {payload['official_attempted']} "
                "official tests failed",
                payload.get("official_output", ""),
            )
        else:
            report.add(
                OK,
                f"{plural(payload['official_attempted'], 'official test')} passed",
            )
    elif payload.get("official_error"):
        report.add(FAIL, "the official tests could not be run", payload["official_error"])


# --------------------------------------------------------------------------
# Receipt
# --------------------------------------------------------------------------


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def build_receipt(task, ready, per_file):
    """A short line the student pastes into Moodle.

    It is derived from the contents of the checked files, so a receipt that
    does not match the uploaded files can be spotted by re-running this
    script on them. It is a nudge, not a security token.
    """
    parts = [VERSION, task, "ready" if ready else "notready"]
    for name, digest, ok in sorted(per_file):
        parts.append(f"{name}:{digest[:16]}:{'p' if ok else 'f'}")
    fingerprint = hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]
    status = "READY" if ready else "NOTREADY"
    return f"Receipt: OMX{VERSION}-task{task}-{status}-{len(per_file)}files-{fingerprint}"


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def ask_for_task():
    """Ask which task to check, for students who press a Run button."""
    valid = ", ".join(TASKS)
    try:
        answer = input(f"Which task are you checking ({valid})? ")
    except EOFError:
        sys.exit(f"error: say which task to check, for example:  --task 2")
    return answer.strip()


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="check_submission.py",
        description="Check an omics_python submission before uploading it to Moodle.",
        epilog="Exercise statements: https://mirodriguezgal.github.io/omics_python/",
    )
    parser.add_argument(
        "--task",
        help="which Moodle task: 1, 2, 3 or 4 (2.1 - 2.4 also accepted); "
        "asked for if left out",
    )
    parser.add_argument(
        "folder",
        nargs="?",
        default=None,
        help="folder holding the files to submit "
        "(default: the folder this script is in)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="only print what this task expects, then exit",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="print only the final verdict and the receipt",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    args = parser.parse_args(argv)

    task = resolve_task(args.task if args.task is not None else ask_for_task())

    if args.list:
        print(describe_task(task))
        return 0

    # By default check the folder the checker sits in, not the current
    # directory: a Run button (VS Code, Spyder, IDLE) or a notebook may start
    # it from elsewhere, and the instructions say to save it next to the files.
    folder = args.folder
    if folder is None:
        folder = os.path.dirname(os.path.abspath(__file__))
    if not os.path.isdir(folder):
        sys.exit(f"error: {folder!r} is not a folder")

    reports = []
    known = allowed_exercises(task)

    overview = Report(f"Submission for {TASKS[task]['title']}  --  folder: {os.path.abspath(folder)}")
    python_files = collect_python_files(folder)
    if not python_files:
        overview.add(
            FAIL,
            "no .py file found in this folder",
            "Run this script from the folder that holds the files you are "
            "about to upload.",
        )

    found, surnames, others = {}, [], []
    for path in python_files:
        stem = os.path.basename(path)[:-3]
        surname, exercise = split_filename(stem, known)
        if exercise is None:
            others.append(path)
        else:
            found.setdefault(exercise, path)
            surnames.append(surname)

    helpers, strays = find_helpers(found.values(), others)
    unknown = [os.path.basename(path) for path in strays]

    check_selection(task, found, unknown, overview)
    for path, importer in sorted(helpers.items()):
        overview.add(
            WARN,
            f"{os.path.basename(path)} is imported by {importer}, so it is "
            "accepted as a helper module",
            "Upload it to Moodle together with your other files: without it, "
            f"{importer} cannot run.",
        )
    check_surnames(surnames, overview)
    check_commentary(folder, overview)
    check_lookalikes(folder, overview)
    reports.append(overview)

    per_file = []
    to_check = sorted(found.items()) + [(None, path) for path in sorted(helpers)]
    for exercise, path in to_check:
        label = exercise or "helper module"
        report = Report(f"{os.path.basename(path)}  ({label})")
        # utf-8-sig: a file saved by a Windows editor may start with a BOM,
        # which Python itself accepts but ast.parse() would reject.
        with open(path, encoding="utf-8-sig", errors="replace") as handle:
            source = handle.read()
        runnable, has_doctests = check_structure(path, source, report)
        if runnable:
            if exercise:
                check_data_files(folder, exercise, report)
            run_doctests(folder, path, exercise, report, has_doctests)
        reports.append(report)
        per_file.append((os.path.basename(path), sha256_file(path), not report.failed()))

    ready = python_files and not any(report.failed() for report in reports)

    if not args.quiet:
        print()
        for report in reports:
            report.print()

    print("=" * 72)
    if ready:
        print("READY TO SUBMIT")
        print("Paste the line below into the assignment's online-text box in Moodle.")
    else:
        print("NOT READY")
        print("Fix the [FAIL] items above and run this script again.")
        print("Anything marked [warn] will not block you, but read it.")
    print(build_receipt(task, bool(ready), per_file))
    print("=" * 72)

    return 0 if ready else 1


if __name__ == "__main__":
    status = main()
    # In Jupyter (%run) a non-zero sys.exit() prints a frightening
    # "SystemExit" traceback under the verdict; the verdict says it all.
    if not hasattr(builtins, "__IPYTHON__"):
        sys.exit(status)
