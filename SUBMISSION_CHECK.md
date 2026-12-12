# Checking your submission

Run `check_submission.py` on your files **before** you upload anything to
Moodle. It reports what is wrong and ends in either `READY TO SUBMIT` or
`NOT READY`.

The same instructions, with the troubleshooting table, are on the course site:
<https://mirodriguezgal.github.io/omics_python/submission_check.html>

New to Python files? How to install Anaconda / VS Code and create a `.py` with
JupyterLab or VS Code:
[Windows](https://mirodriguezgal.github.io/omics_python/setup_windows.html) ·
[macOS](https://mirodriguezgal.github.io/omics_python/setup_mac.html)

Only Python 3 is needed. Two exercises (`exp_freq`, `score_seqs_substmat`) also
need Biopython; the script says so plainly rather than showing a traceback.
Install it (`conda install biopython`) before checking those two: with
no Biopython their doctests cannot run, so the check cannot pass.

The last task, the **web application**, is checked by a different script,
`check_webapp.py`, which drives the running app instead of doctesting files. Its
instructions are in the tutorial itself:
<https://mirodriguezgal.github.io/omics_python/webapp_tutorial.pdf>

## 1. Prepare the folder

Put everything you are handing in into one folder:

- one `.py` file per exercise, named `<Surname>_<exercise>.py` — for example
  `Rodriguez_palindromes.py`. Spell the exercise exactly as on the site.
- your commentary as a `.pdf`.
- any data file the exercise reads, **next to** your `.py`. The tests open them
  by bare name: `promoters` needs `sequence.fasta`, `rna_to_prot` needs
  `gencode.txt`, `gc_content_cds` needs `brca1_cds.dna`.

## 2. Download the checker

In the browser, right-click
[check_submission.py](https://raw.githubusercontent.com/mirodriguezgal/omics_python/main/check_submission.py)
→ *Save link as…*, and save it in **the same folder as the `.py` files** you
want to check, named exactly `check_submission.py`.

## 3. Run it

Open a terminal **in that folder**: in JupyterLab, open the folder in the file
panel, then *File > New > Terminal*; in VS Code, *File > Open Folder…*, then
*Terminal > New Terminal*; otherwise Anaconda Prompt (Windows) or Terminal
(macOS), then `cd` and drag the folder into the window.

```bash
python -m doctest -v Rodriguez_palindromes.py   # just your doctests, one file
python check_submission.py --task 2 .           # the full check; task 2 as example
python check_submission.py --task 2 --list      # what this task expects
```

Use `python3` instead of `python` if the Mac terminal says `command not found`.

`--task` takes `1`, `2`, `3` or `4`; the slide numbering `2.1`–`2.4` also works.

## 4. Read the result

| Mark | Meaning |
| --- | --- |
| `[ok]` | that check passed |
| `[FAIL]` | blocks you — fix it and run again |
| `[warn]` | does not block you, but read it (usually a missing PDF or data file) |

A successful run ends like this:

```
========================================================================
READY TO SUBMIT
Paste the line below into the assignment's online-text box in Moodle.
Receipt: OMX1.0-task2-READY-2files-fe1f7958914d
========================================================================
```

Paste the `Receipt` line into the assignment's online-text box in Moodle.

## What it checks

1. the folder holds the files the task asks for, no more and no fewer;
   a file from another exercise is accepted as a *helper module* only if one
   of the submitted files imports it (e.g. promoters re-using `rev_compl()`
   via `from Surname_complementary import rev_compl`); it must then be
   uploaded too;
2. each file is named `<Surname>_<exercise>.py`, all with the same surname;
3. a commentary `.pdf` is present;
4. each file compiles;
5. nothing runs when the file is imported;
6. every function has a docstring, and at least one carries doctests;
7. the doctests all pass.

Exit status is `0` for `READY TO SUBMIT` and `1` otherwise, so it can be used in
a script.

## How your files must be shaped

All tested code lives **inside functions**, each with a docstring carrying the
doctests from its exercise page. Nothing may run on import, so printing goes
under a guard. A doctest compares a *value*, so functions must **return** their
result — where an older statement says "print", return the same content and
print it under the guard:

```python
"""One line saying what this module does."""


def palin1(seq):
    """Say whether seq is a palindrome.

    >>> palin1('ACCTAGGT')
    True
    >>> palin1('GCCGAGGT')
    False
    """
    return seq == rev_compl(seq)


if __name__ == "__main__":
    print(palin1("ACCTAGGT"))
```

## Notes for the instructor

- The task/exercise sets live in the `TASKS` dictionary at the top of
  `check_submission.py`. If a week's options change, edit that dictionary and
  the matching Moodle description together.
- Student code is imported and doctested in a **child process**, with `stdin`
  closed and a 60-second timeout (`DOCTEST_TIMEOUT`), so a crash, an endless
  loop or a stray `input()` cannot hang the check. `cwd` is the submission
  folder so that `open("sequence.fasta")` resolves.
- The receipt is derived from the SHA-256 of each checked file, so re-running
  the script on the downloaded submission reproduces the receipt the student
  pasted. A receipt that does not match means the files changed after checking.
  It is a nudge, not a security token — a student can read the script. A truly
  enforced gate needs a server-side runner or a Moodle plugin such as VPL or
  CodeRunner.
- **Optional stronger gate:** the checker already runs the *official* tests when
  a file `reference_tests/<exercise>.txt` sits next to it, using
  `doctest.testfile(..., globs=vars(module))`, and reports it as a separate
  authoritative check. Exercises without such a file are unaffected, so it can
  be rolled out one exercise at a time. Nothing is published yet, because
  covering only some exercises would gate those harder than the rest.
