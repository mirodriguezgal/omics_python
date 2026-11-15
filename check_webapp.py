#!/usr/bin/env python3
"""
check_webapp.py -- pre-submission validator for the Flask bioinformatics web app.

Students run this BEFORE uploading to Moodle. It does not eyeball the code; it
actually starts the student's Flask app in test mode and drives it through
known requests, the same way a human grader clicking through the browser would,
then checks the rendered page actually contains the correct answer.

WHAT IT CHECKS
    * required files/folders are present (app.py, seqtools.py, templates/, ...)
    * transform_input.html really has the two new radio buttons
    * app.py can be imported and defines a Flask app object named `app`
    * GET /                       -> loads
    * GET /motif_input.html       -> loads
    * POST /motif_results.html    -> correctly reports a motif IS present
    * POST /motif_results.html    -> correctly reports a motif is NOT present
    * GET /transform_input.html   -> loads
    * POST /transform_results.html, transform=transcribe   -> correct RNA
    * POST /transform_results.html, transform=translate    -> correct protein
    * POST /transform_results.html, transform=complement          -> correct complement
    * POST /transform_results.html, transform=reverse_complement  -> correct rev-comp
    * the student's own extra tool, using the example THEY declared in
      extra_tool.json (see extra_tool.json.example) -- the same idea as a
      doctest, but for a web route: you provide one worked example, the
      checker replays it and confirms the app reproduces it.

The two "mandatory extension" checks require your transform_input.html radio
buttons to use these exact `value` attributes (the visible label text is up to
you): value="complement" and value="reverse_complement". This is exactly like
the file-naming convention in the other tasks: a fixed contract so the checker
can find your work, style is still yours to choose.

Correct answers for transcribe/translate/complement/reverse_complement are
computed on the fly with Biopython, not hard-coded, so the checker matches
whatever Biopython version is installed.

USAGE  (save this file inside your project folder, next to app.py)
    %run check_webapp.py                   # in a Jupyter notebook cell
    python check_webapp.py                 # checks the folder this file is in
    python check_webapp.py --dir bioapp    # checks a specific project folder
    python check_webapp.py --json .        # machine-readable output

EXIT CODE is 0 when everything passes, 1 otherwise.

This executes the student's OWN app.py in a subprocess with a timeout. That is
safe for a student checking their own code. If deployed server-side to check
code from others, run it inside a sandbox/container -- the timeout is a safety
net, not a security boundary.
"""

import argparse
import builtins
import datetime
import hashlib
import json
import os
import subprocess
import sys
import textwrap

TIMEOUT = 25  # seconds the whole in-process check may take

REQUIRED_FILES = [
    "app.py",
    "seqtools.py",
    os.path.join("templates", "index.html"),
    os.path.join("templates", "layout.html"),
    os.path.join("templates", "motif_input.html"),
    os.path.join("templates", "motif_results.html"),
    os.path.join("templates", "transform_input.html"),
    os.path.join("templates", "transform_results.html"),
]

STATIC_IMAGE = os.path.join("static", "nice_dna.jpg")

EXTRA_TOOL_SPEC = "extra_tool.json"
EXTRA_TOOL_REQUIRED_KEYS = {"name", "input_route", "results_route", "form_data", "expect_contains"}

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
_RANK = {PASS: 0, WARN: 1, FAIL: 2}
_USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
def _c(t, code):
    return f"\033[{code}m{t}\033[0m" if _USE_COLOR else t
STYLE = {PASS: lambda s: _c(s, "32"), WARN: lambda s: _c(s, "33"), FAIL: lambda s: _c(s, "31")}


def worst(statuses):
    return max(statuses, key=lambda s: _RANK[s], default=PASS)


# --------------------------------------------------------------------------- #
# Structural checks that don't need to import the app                         #
# --------------------------------------------------------------------------- #

def check_files_present(project_dir):
    results = []
    for rel in REQUIRED_FILES:
        full = os.path.join(project_dir, rel)
        if os.path.isfile(full):
            results.append((rel, PASS, "found."))
        else:
            results.append((rel, FAIL, "missing."))
    full = os.path.join(project_dir, STATIC_IMAGE)
    if os.path.isfile(full):
        results.append((STATIC_IMAGE, PASS, "found."))
    else:
        results.append((STATIC_IMAGE, WARN,
                        "missing. layout.html asks for it, so the header image "
                        "will be broken (not blocking: rename the <img> src if "
                        "you used another image)."))
    return results


def check_radio_buttons(project_dir):
    """The live checks POST `transform` directly, so a student could satisfy them
    with the route branches alone. A human clicking through the app needs the
    radio buttons too, so look for them in the template."""
    path = os.path.join(project_dir, "templates", "transform_input.html")
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            html = fh.read()
    except OSError as e:
        return ("transform_input.html", FAIL, f"could not read it: {e}")
    missing = [v for v in ("complement", "reverse_complement")
               if f'value="{v}"' not in html and f"value='{v}'" not in html]
    if missing:
        return ("radio buttons", FAIL,
                "transform_input.html has no radio button with value=" +
                " or value=".join(f'"{v}"' for v in missing) +
                ". The route may work, but nobody can reach it from the form.")
    return ("radio buttons", PASS, 'value="complement" and value="reverse_complement" found.')


def load_extra_tool_spec(project_dir):
    """Return (spec_dict_or_None, Check-tuple). The spec is student-declared:
    it names their own extra route and gives ONE worked example, the same
    contract as a doctest -- they write the example, we replay it."""
    path = os.path.join(project_dir, EXTRA_TOOL_SPEC)
    if not os.path.isfile(path):
        return None, (EXTRA_TOOL_SPEC, FAIL,
                      f"'{EXTRA_TOOL_SPEC}' not found. Describe your extra tool "
                      "and one worked example there (see extra_tool.json.example).")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        return None, (EXTRA_TOOL_SPEC, FAIL, f"could not parse as JSON: {e}")

    missing = EXTRA_TOOL_REQUIRED_KEYS - spec.keys()
    if missing:
        return None, (EXTRA_TOOL_SPEC, FAIL,
                      "missing key(s): " + ", ".join(sorted(missing)) + ".")
    if not str(spec.get("input_route", "")).startswith("/"):
        return None, (EXTRA_TOOL_SPEC, FAIL, "'input_route' must start with '/'.")
    if not str(spec.get("results_route", "")).startswith("/"):
        return None, (EXTRA_TOOL_SPEC, FAIL, "'results_route' must start with '/'.")
    if not isinstance(spec.get("form_data"), dict) or not spec["form_data"]:
        return None, (EXTRA_TOOL_SPEC, FAIL, "'form_data' must be a non-empty object.")
    expect = spec.get("expect_contains")
    if isinstance(expect, str):
        spec["expect_contains"] = [expect]
    elif not (isinstance(expect, list) and expect):
        return None, (EXTRA_TOOL_SPEC, FAIL,
                      "'expect_contains' must be a non-empty string or list of strings.")
    tutorial_routes = {"/", "/motif_input.html", "/motif_results.html",
                       "/transform_input.html", "/transform_results.html"}
    if str(spec["results_route"]) in tutorial_routes:
        return None, (EXTRA_TOOL_SPEC, FAIL,
                      f"'results_route' is {spec['results_route']}, one of the routes "
                      "the tutorial gives you. The extra tool must be your own new "
                      "route, with its own templates.")
    return spec, (EXTRA_TOOL_SPEC, PASS, f"describes '{spec.get('name', 'extra tool')}'.")


# --------------------------------------------------------------------------- #
# The in-process runner: executed in a SEPARATE PYTHON PROCESS via subprocess #
# so a hang or crash in the student's app.py can't take the checker down.     #
# --------------------------------------------------------------------------- #

_RUNNER_SOURCE = r'''
import sys, os, json, importlib.util

project_dir, extra_tool_json = sys.argv[1], sys.argv[2]
sys.path.insert(0, project_dir)
os.chdir(project_dir)  # Flask resolves templates/ and static/ relative to cwd here
results = []

def record(name, ok, message):
    results.append({"name": name, "status": "PASS" if ok else "FAIL", "message": message})

# Never let the dev server actually start, no matter how app.py is written.
try:
    import flask
    flask.Flask.run = lambda self, *a, **k: None
except Exception as e:
    print(json.dumps({"fatal": f"could not import Flask: {e}. Is Flask installed? "
                                 "Install it (in a notebook cell: %pip install flask; "
                                 "in Anaconda Prompt/Terminal: conda install flask)"}))
    sys.exit(0)

try:
    from Bio.Seq import Seq
except Exception as e:
    print(json.dumps({"fatal": f"could not import Biopython: {e}. "
                                 "Install it (in a notebook cell: %pip install biopython; "
                                 "in Anaconda Prompt/Terminal: conda install biopython)"}))
    sys.exit(0)

app_path = os.path.join(project_dir, "app.py")
try:
    spec = importlib.util.spec_from_file_location("student_bioapp", app_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
except Exception as e:
    print(json.dumps({"fatal": f"app.py crashed on import: {type(e).__name__}: {e}"}))
    sys.exit(0)

flask_app = getattr(mod, "app", None)
if flask_app is None:
    print(json.dumps({"fatal": "app.py has no module-level variable named `app` "
                                 "(expected `app = Flask(__name__)`)."}))
    sys.exit(0)

flask_app.config["TESTING"] = True
client = flask_app.test_client()

def get(route):
    try:
        r = client.get(route)
        return r.status_code, r.get_data(as_text=True)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

def post(route, data):
    try:
        r = client.post(route, data=data)
        return r.status_code, r.get_data(as_text=True)
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"

def explain(status, body, route, method):
    """A short reason instead of 200 characters of Flask's own error page."""
    if status is None:
        return f"{method} {route} raised {body}"  # body is the exception text
    if status == 404:
        return (f"{method} {route} -> 404: no such route. Did you add "
                f'@app.route("{route}") and its function to app.py?')
    if status == 405:
        return (f"{method} {route} -> 405: the route exists but does not accept "
                f"{method}. Add methods=[\"POST\"] to its @app.route.")
    if status == 400:
        return (f"{method} {route} -> 400: the route asked for a form field that "
                "was not sent. Check the name= of your form inputs.")
    return f"{method} {route} -> {status}. " + (body[:150] if isinstance(body, str) else "")

def check_get(name, route):
    status, body = get(route)
    if status == 200:
        record(name, True, f"GET {route} -> 200 OK.")
    else:
        record(name, False, explain(status, body, route, "GET"))

def check_contains(name, route, data, expected_list, status_hint=""):
    status, body = post(route, data)
    if status != 200:
        record(name, False, explain(status, body, route, "POST"))
        return
    missing = [e for e in expected_list if e.lower() not in body.lower()]
    if missing:
        record(name, False,
               f"POST {route} {status_hint}-> response did not contain: " +
               "; ".join(repr(m) for m in missing) + ". "
               "(check the branch in your route function for this case)")
    else:
        record(name, True, f"POST {route} {status_hint}-> produced the expected output.")

# --- fixed routes from the tutorial ---------------------------------------
check_get("index", "/")
check_get("motif_input", "/motif_input.html")

check_contains("motif_present", "/motif_results.html",
                {"input_seq": "ATGCATGCAAGGTT", "motif_seq": "AAGG"},
                ["DOES contain the motif"])
check_contains("motif_absent", "/motif_results.html",
                {"input_seq": "ATGCATGCAAGGTT", "motif_seq": "TTTTTT"},
                ["does NOT contain the motif"])

check_get("transform_input", "/transform_input.html")

seq = "ATGCGT"
rna = str(Seq(seq).transcribe())
check_contains("transcribe", "/transform_results.html",
                {"input_seq": seq, "transform": "transcribe"}, [rna])

cod_seq = "ATGGGATAG"
protein = str(Seq(cod_seq).translate())
check_contains("translate", "/transform_results.html",
                {"input_seq": cod_seq, "transform": "translate"}, [protein])

# --- Part 3 of the tutorial: mandatory extensions --------------------------
comp = str(Seq(seq).complement())
check_contains("complement", "/transform_results.html",
                {"input_seq": seq, "transform": "complement"}, [comp],
                status_hint="(needs a radio button with value=\"complement\") ")

revcomp = str(Seq(seq).reverse_complement())
check_contains("reverse_complement", "/transform_results.html",
                {"input_seq": seq, "transform": "reverse_complement"}, [revcomp],
                status_hint="(needs a radio button with value=\"reverse_complement\") ")

# --- Part 3 of the tutorial: the student's own extra tool ------------------
if extra_tool_json and extra_tool_json != "-":
    try:
        with open(extra_tool_json, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
    except Exception as e:
        record("extra_tool", False, f"could not read extra_tool.json in runner: {e}")
        spec = None
    if spec:
        check_get("extra_tool_input", spec["input_route"])
        expect = spec["expect_contains"]
        if isinstance(expect, str):
            expect = [expect]
        check_contains("extra_tool_result", spec["results_route"], spec["form_data"], expect)

print(json.dumps({"results": results}))
'''


def run_flask_checks(project_dir, extra_tool_path):
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _RUNNER_SOURCE, project_dir, extra_tool_path or "-"],
            capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return [("flask-checks", FAIL,
                 f"Did not finish within {TIMEOUT}s. Does a route block or loop forever?")]
    try:
        out = json.loads((proc.stdout or "").strip().splitlines()[-1]) if proc.stdout.strip() else {}
    except (json.JSONDecodeError, IndexError):
        tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        return [("flask-checks", FAIL, "Could not run the app. " + tail)]

    if "fatal" in out:
        return [("flask-checks", FAIL, out["fatal"])]
    return [(r["name"], r["status"], r["message"]) for r in out.get("results", [])]


# --------------------------------------------------------------------------- #
# Reporting                                                                    #
# --------------------------------------------------------------------------- #

def make_receipt(project_dir, passed):
    """Like check_submission.py's receipt: friction, not security. Binding it to
    the content of app.py (and extra_tool.json, if present) means two different
    submissions on the same day can't produce the same receipt by coincidence."""
    day = datetime.date.today().strftime("%Y%m%d")
    h = hashlib.sha256()
    for rel in ("app.py", EXTRA_TOOL_SPEC):
        full = os.path.join(project_dir, rel)
        if os.path.isfile(full):
            with open(full, "rb") as fh:
                h.update(fh.read())
    digest = h.hexdigest()[:6].upper()
    return f"OMX-WEB-{day}-{digest}-{'PASS' if passed else 'FAIL'}"


def print_report(file_checks, extra_tool_check, flask_checks, receipt, overall):
    line = "=" * 68
    print(line)
    print("  omics_python  --  web app pre-submission check")
    print(line)

    print("\nProject files")
    for name, status, msg in file_checks:
        print(f"    {STYLE[status](status):<14} {name:<28} {msg}")

    print("\nExtra-tool declaration")
    name, status, msg = extra_tool_check
    print(f"    {STYLE[status](status):<14} {name:<28} {msg}")

    print("\nLive app checks (Flask test client)")
    for name, status, msg in flask_checks:
        print(f"    {STYLE[status](status):<14} {name:<28} {msg}")

    print("\n" + line)
    verdict = "READY TO SUBMIT" if overall else "NOT READY -- fix the items above"
    print("  RESULT: " + STYLE[PASS if overall else FAIL](verdict))
    print("  Receipt: " + receipt)
    print(line)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the Flask bioinformatics web app before submitting.")
    ap.add_argument("dir", nargs="?", default=None,
                    help="Project folder containing app.py (default: the folder this script is in)")
    ap.add_argument("--dir", dest="dir_opt", default=None, help="Same as the positional argument.")
    ap.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of a report.")
    args = ap.parse_args(argv)
    # Default to the checker's own folder, so a Run button (VS Code, Spyder)
    # or a notebook started elsewhere still checks the project it sits in.
    project_dir = os.path.abspath(
        args.dir_opt or args.dir or os.path.dirname(os.path.abspath(__file__)))

    if not os.path.isdir(project_dir):
        print(f"'{project_dir}' is not a directory.")
        return 2

    file_checks = check_files_present(project_dir)
    file_checks.append(check_radio_buttons(project_dir))
    spec, extra_tool_check = load_extra_tool_spec(project_dir)
    extra_tool_path = os.path.join(project_dir, EXTRA_TOOL_SPEC) if spec else None

    if any(status == FAIL for name, status, _ in file_checks if name == "app.py"):
        flask_checks = [("flask-checks", FAIL, "app.py is missing; skipped live checks.")]
    else:
        flask_checks = run_flask_checks(project_dir, extra_tool_path)

    all_statuses = ([s for _, s, _ in file_checks] +
                    [extra_tool_check[1]] +
                    [s for _, s, _ in flask_checks])
    overall = worst(all_statuses) != FAIL
    receipt = make_receipt(project_dir, overall)

    if args.json:
        print(json.dumps({
            "overall": PASS if overall else FAIL,
            "receipt": receipt,
            "files": [{"name": n, "status": s, "message": m} for n, s, m in file_checks],
            "extra_tool": {"name": extra_tool_check[0], "status": extra_tool_check[1], "message": extra_tool_check[2]},
            "flask_checks": [{"name": n, "status": s, "message": m} for n, s, m in flask_checks],
        }, indent=2))
    else:
        print_report(file_checks, extra_tool_check, flask_checks, receipt, overall)

    return 0 if overall else 1


if __name__ == "__main__":
    status = main()
    # In Jupyter (%run) a non-zero sys.exit() prints a frightening
    # "SystemExit" traceback under the verdict; the verdict says it all.
    if not hasattr(builtins, "__IPYTHON__"):
        sys.exit(status)
