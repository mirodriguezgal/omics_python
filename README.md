# omics_python — course exercise collection

Source of truth for the programming exercises used in the *omics with Python*
course. Published with GitHub Pages at
<https://mirodriguezgal.github.io/omics_python/>.

Students submit their work in **Moodle** (one assignment per task; a `.py` file
plus a `.pdf` commentary). This repository holds the exercise statements, the
pre-submission checker, and the instructor's bookkeeping — not the submissions.

> **Exercise names are frozen.** Recorded videos and slides refer to exercises by
> name (`amino_3to1`, `dipeptides`, `promoters`, …). Never rename an exercise or
> its file; add, don't restructure.

## Repository layout

```
omics_python/
├── index.html            # the exercise index — 8 sections, 58 exercises
├── submission_check.html # student-facing: how to run the checker
├── setup_windows.html    # student-facing: install Anaconda/VS Code, create a .py (Windows)
├── setup_mac.html        # the same for macOS; both linked from submission_check.html
├── <exercise>.html       # one page per exercise (see "Anatomy of a page")
├── *.fasta *.dna *.txt *.fa   # data files the exercises read
├── check_submission.py   # the pre-submission gate students download
├── SUBMISSION_CHECK.md   # the same instructions, for the repo
├── webapp_tutorial.pdf   # the last task: the Flask web-app tutorial (Moodle handout)
├── webapp_starter/       # the starter app students build on (app.py, templates/, static/)
├── check_webapp.py       # the pre-submission gate for the web app
├── validate_official_tests.py  # instructor: verify the Tests blocks are correct
├── README.md             # this file
└── .gitignore            # hides reference/ so solutions never get committed
```

There is **no static site generator** — no Jekyll, Quarto or MkDocs config. Every
page is hand-written HTML with a small inline `<style>` block, and every internal
link is relative. `.nojekyll` tells GitHub Pages to publish the files verbatim
instead of running them through Jekyll.

Data files sit next to the pages because the statements link to them relatively
(e.g. `promoters.html` links to `sequence.fasta`), so the same link works locally
and on the published site.

## Previewing the site locally

No build step. Either open `index.html` in a browser, or serve the folder so that
relative links and data-file downloads behave exactly as they do in production:

```bash
python3 -m http.server 8000
# then open http://localhost:8000/
```

## Anatomy of an exercise page

Each page follows the same skeleton. Copy an existing page rather than writing one
from scratch:

| Section | Purpose |
| --- | --- |
| `<h1>` | the exercise name, identical to the filename |
| `<h2>Description</h2>` | the statement. **Do not reword** — the videos follow this text |
| `<h2>Hint</h2>` | optional nudges, module suggestions, expected magnitudes |
| `<h2>Examples</h2>` | human-readable input/output illustrations |
| `<h2>Tests</h2>` | the **official doctests** students paste into their docstring |
| footer | `Back to index` link, optional `Related exercises` list |

`Tests` is the authoritative part: it fixes the function names, their signatures
and their return values, and it is what the pre-submission checker runs. 53 of the
58 pages have one; the five without are warm-ups students never submit
(`gc_content`, `gc_content_input`, `g_or_c`, `join_cds`, `tetrapeptides`).
Every submittable exercise has one.

**Function names come from the page, not from the exercise name.** An exercise may
require several functions with their own names — `promoters`, for instance,
specifies `read_fasta(filename)` and `find_matches(motif, dna)`. Follow whatever
each page's `Tests` block already declares.

Because doctests need a value to compare against, a function must **return** its
result. Where the older statements say "print", the function returns the same
content and any printing happens under an `if __name__ == "__main__":` guard.

## Adding or editing an exercise

1. Copy the closest existing page to `<new_name>.html`.
2. Update the `<h1>`, `Description`, `Hint` and `Examples`.
3. Write the `Tests` block, then verify it with
   `python3 validate_official_tests.py <new_name>` before committing — a wrong
   official doctest blocks every student.
4. Add a link to the appropriate section of `index.html`:
   ```html
   <div class="exercise">
     <h3 class="exercise-description"><a href="<new_name>.html"><new_name></a></h3>
   </div>
   ```
5. Commit the page and the index change together.

To check that no page and no index entry has gone stale:

```bash
# every exercise file is linked from the index, and every index link exists
diff <(grep -o 'href="[a-z_0-9]*\.html"' index.html | sed 's/href="//;s/"//' | sort) \
     <(ls *.html | grep -v -e '^index.html$' -e '^setup_' | sort)

# which pages still lack an official-tests block
for f in *.html; do [ "$f" = index.html ] && continue
  grep -q '<h2>Tests</h2>' "$f" || echo "no Tests block: $f"; done
```

The exercise pages use CRLF line endings. Keep them: rewriting a page with a
tool that normalises newlines turns a one-line change into a whole-file diff.

## Reference solutions

Solutions are **not kept in this repository** — it is public and the exercises are
reused across years. They live in a separate private repository, one file per
exercise, each carrying that exercise's official doctests so the statements stay
verifiable:

```bash
for f in reference/*.py; do python3 -m doctest "$f" || echo "FAILED: $f"; done
```

`reference/` is in `.gitignore` as a second line of defence, so a stray solution
file cannot be committed here by accident.

That only proves the docstrings inside the solutions pass. To prove that the
**published** `Tests` blocks are correct, run the validator: it lifts each block
straight out of the `.html` and runs it against `reference/<exercise>.py`, so the
site and the solutions cannot drift apart unnoticed.

```bash
python3 validate_official_tests.py              # every page that has a solution
python3 validate_official_tests.py promoters    # just one
```

It exits non-zero if any published example is wrong, which makes it the natural
thing for a GitHub Action to run — though the action would need access to the
solutions, so it only makes sense if `reference/` is reachable from CI.

Two exercises need **Biopython** (`pip install biopython`): `exp_freq` and
`score_seqs_substmat`.

## Pre-submission checker

`check_submission.py` sits at the repo root. Students save that one file (browser
*Save link as…*) into the folder they are about to upload and run it there.
Most use Anaconda on Windows or macOS and have never opened a terminal, so the
checker is built to be run three ways:

```text
%run check_submission.py --task 2         # JupyterLab notebook cell
python check_submission.py --task 2       # Anaconda Prompt / Terminal
(Run button in VS Code or Spyder)         # asks "Which task?" when --task is left out
```

With no folder argument it checks the folder **it sits in**, not the current
directory, so a Run button started from elsewhere still checks the right files.
Under `%run` it skips the final `sys.exit()`, which would otherwise print a
`SystemExit` traceback under every `NOT READY`. It also warns about notebooks
and `*.py.txt` files (hidden extensions), the two usual non-programmer slips.

It reports per file and ends in `READY TO SUBMIT` or `NOT READY` (exit status 0
or 1), plus a `Receipt` line that students paste into the Moodle assignment's
online-text field. Student code is imported and doctested in a child process
with `stdin` closed and a 60-second timeout, so an endless loop or a stray
`input()` cannot hang the check.

The student-facing instructions live in two places, kept in step with each other:
[`SUBMISSION_CHECK.md`](SUBMISSION_CHECK.md) for the repo, and
`submission_check.html` for the published site, which the index links to.

Whenever a week's options change, edit the checker's `TASKS` dictionary and the
matching Moodle description together.

The receipt is a nudge, not a lock — a student can read the script. It is derived
from the SHA-256 of each checked file, so re-running the checker on a downloaded
submission reproduces the receipt the student pasted; a mismatch means the files
changed after checking.

An optional stronger gate is already wired in: when a file
`reference_tests/<exercise>.txt` sits next to the checker, it runs those
*official* tests against the student's functions and reports them as a separate
authoritative check, so a student's own weak doctests are not enough. Exercises
without such a file are unaffected. Nothing is published yet — covering only some
exercises would gate those harder than the rest — so `reference_tests/` is in
`.gitignore` for now.

## The web-app task

The last task is not an exercise page but a small Flask application:
`webapp_tutorial.pdf` is the statement — the same handout as in Moodle, the one
page of this repository that is a PDF rather than HTML — and `webapp_starter/`
the working minimal app students start from — two Python files, six templates, one image, plus `app_motif.py` and
`app_transform.py`, whose routes they paste into `app.py`, and
`extra_tool.json.example`. `web_app.zip` (linked from row 6 of `index.html`)
is that folder plus the tutorial PDF, zipped as `web_app/`; rebuild it whenever
`webapp_starter/` changes.

Graded part: two extra transformations (complementary and reverse complementary)
and one tool of the student's own, with its own routes and templates.

`check_webapp.py` is its checker, downloaded the same way as
`check_submission.py`:

```bash
wget https://raw.githubusercontent.com/mirodriguezgal/omics_python/main/check_webapp.py
python3 check_webapp.py .
```

It accepts the same three ways of running as `check_submission.py`, and with
no argument checks the folder it sits in. The tutorial PDF still shows only the
`wget` / `python3` commands.

It imports the student's `app.py` in a child process (with `Flask.run` stubbed
out and a 25-second timeout, so a stray `app.run()` or a blocking route cannot
hang it), then drives the app through Flask's test client: `/`, both motif cases,
the four transform options, and the student's own tool. Expected RNA, protein,
complement and reverse complement are computed with Biopython at check time, not
hard-coded, so the checker agrees with whatever Biopython version is installed.

Two fixed contracts let the checker find the student's work, exactly like the
file-naming convention elsewhere: the two new radio buttons must use
`value="complement"` and `value="reverse_complement"`, and the student's own tool
is declared in `extra_tool.json` (routes, form fields, and one worked example the
checker replays — the same idea as a doctest, for a route). Editing the tutorial
means editing the checker's contracts with it.

Needs Flask and Biopython: `python3 -m pip install flask biopython`.

## Which exercises students may submit

| Moodle task | Requirement |
| --- | --- |
| 2.1 | `dipeptides` |
| 2.2 | exactly 2 of `gc_content_cds`, `count_matches`, `count_repeated`, `amino_3to1`, `dna_rna_protein`, `complementary`, `palindromes` |
| 2.3 | `promoters` (mandatory) plus exactly 1 of `frames`, `rna_to_prot`, `overlaps` |
| 2.4 | exactly 2 of `exp_freq`, `score_seqs` (`score_seqs_gap` / `score_seqs_substmat` also accepted), `kmers`, `indexing` |
| 5 | a quiz in Moodle, nothing to hand in here |
| 6 | the web app: the project folder zipped, plus the PDF |

Submitted files are named `<Surname>_<exercise>.py`.

## Publishing

GitHub Pages serves the `main` branch, root folder. Pushing to `main` republishes;
there is no build to wait on beyond the Pages deployment itself. Work on a branch
and merge, so `main` is always a publishable state.
