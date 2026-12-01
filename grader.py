"""
CS201P Assignment 1 (Fall 2026) auto-grader.

Usage:
    python grader.py SUBMISSIONS_DIR [-o OUTPUT_DIR] [-j WORKERS]

Every file under SUBMISSIONS_DIR is one submission. The student's VU ID is
taken from the file name (or its parent folders), e.g. BC123456789.cpp.

Writes:
    OUTPUT_DIR/results.csv   one row per submission (marks, comments, flags)
    OUTPUT_DIR/logs/*.txt    compiler output, program output, expected values
"""

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed

# ----------------------------------------------------------------------------
# Assignment constants
# ----------------------------------------------------------------------------
TOTAL_MARKS = 20
RATE_5L = 70
RATE_19L = 180
DISCOUNT_MIN_QTY = 50
DISCOUNT_RATE = 0.10
GENERIC_IDS = {"123456789"}           # example IDs from the handout / rubric

COMPILE_ERROR_PENALTY = 2             # per compile-time error
MANY_ERRORS_THRESHOLD = 7             # more than this many errors ...
MANY_ERRORS_MARKS = 5                 # ... and relevant code -> 5 marks
GENERIC_ID_PENALTY = 2
RUN_TIMEOUT = 10                      # seconds per program run
COMPILE_TIMEOUT = 60

COMMENT_GENERIC_ID = "Student own id is not mentioned/ not used in computation."
COMMENT_COMPILE = "Compile time errors."
COMMENT_FORMAT = "Invalid format"
COMMENT_WRONG_FILE = "Wrong file submitted (not related to this assignment)."

ARCHIVE_EXTS = {".zip", ".rar", ".7z"}


FILE_KINDS = {
    "Word document": [".doc", ".docx", ".rtf", ".odt"],
    "PDF document": [".pdf"],
    "image": [".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff"],
    "text file": [".txt"],
    "HTML file": [".html", ".htm", ".mhtml"],
    "Dev-C++ project file": [".dev"],
    "Dev-C++ layout file": [".layout"],
    "Code::Blocks project file": [".cbp"],
    "Visual Studio project file": [".sln", ".vcxproj", ".filters", ".user"],
    "compiled program": [".exe"],
    "compiled object file": [".o", ".obj"],
    "makefile": [".win", ".mak"],
    "header file": [".h", ".hpp"],
    "C source file": [".c"],
    "other-language code file": [".py", ".java", ".js", ".cs"],
    "PowerPoint file": [".ppt", ".pptx"],
    "Excel file": [".xls", ".xlsx", ".csv"],
}
_KIND_OF = {e: k for k, exts in FILE_KINDS.items() for e in exts}


def describe_ext(ext):
    """'.png' -> 'image (.png)', '.dev' -> 'Dev-C++ project file (.dev)', '' -> 'file with no extension'."""
    ext = (ext or "").lower()
    if not ext:
        return "file with no extension"
    if ext in ARCHIVE_EXTS:
        return f"{ext[1:].upper()} archive ({ext})"
    if ext in _KIND_OF:
        return f"{_KIND_OF[ext]} ({ext})"
    return f"{ext} file"


def _a(phrase):
    return ("an " if phrase[0].lower() in "aeiouh" and not phrase.lower().startswith(("u", "eu", "hea", "hu")) else "a ") + phrase


def format_comment(ext, inside=None):
    """Invalid-format comment naming what the student actually submitted.
    `inside` lists the file extensions found in an archive that had no .cpp."""
    if ext in ARCHIVE_EXTS:
        kinds = []
        for e in inside or []:
            d = describe_ext(e)
            if d not in kinds:
                kinds.append(d)
        kinds = [_a(k) for k in kinds]
        if len(kinds) > 1:
            kinds = [", ".join(kinds[:-1]) + " and " + kinds[-1]]
        if kinds:
            return (f"{COMMENT_FORMAT}: submitted {_a(describe_ext(ext))} containing "
                    f"{kinds[0]} but no .cpp file. Only .cpp files are accepted.")
        return f"{COMMENT_FORMAT}: submitted {_a(describe_ext(ext))} with no .cpp file inside. Only .cpp files are accepted."
    return f"{COMMENT_FORMAT}: submitted {_a(describe_ext(ext))} instead of a .cpp file."


ID_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2})\s*-?\s*(\d{9})(?!\d)")
BARE_ID_RE = re.compile(r"(?<!\d)(\d{9})(?!\d)")
NUM_RE = re.compile(r"\d+(?:\.\d+)?")

# Force-included into every submission so output survives a timeout kill.
UNBUF_HEADER = r"""
#include <iostream>
#include <cstdio>
static struct GraderUnbuf__ {
    GraderUnbuf__() { std::setvbuf(stdout, 0, _IONBF, 0); std::cout.setf(std::ios::unitbuf); }
} grader_unbuf__;
"""


# ----------------------------------------------------------------------------
# Tool discovery
# ----------------------------------------------------------------------------
def find_gpp(user_path=None):
    candidates = [user_path] if user_path else []
    candidates += [
        r"C:\Program Files (x86)\Dev-Cpp\MinGW64\bin\g++.exe",
        r"C:\Program Files\Dev-Cpp\MinGW64\bin\g++.exe",
        r"C:\MinGW\bin\g++.exe",
        shutil.which("g++"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    sys.exit("ERROR: g++ not found. Install Dev-C++ / MinGW or pass --gpp.")


def find_unrar():
    for c in [
        r"C:\Program Files\WinRAR\UnRAR.exe",
        r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
        r"C:\Program Files\7-Zip\7z.exe",
        shutil.which("unrar"),
        shutil.which("7z"),
    ]:
        if c and os.path.isfile(c):
            return c
    return None


# ----------------------------------------------------------------------------
# Expected values
# ----------------------------------------------------------------------------
def expected_for(id_digits):
    digits = [int(c) for c in id_digits[-5:]]
    orders = []
    for i, d in enumerate(digits):
        qty = d * 10
        rate = RATE_5L if i < 3 else RATE_19L
        orig = qty * rate
        disc = orig * DISCOUNT_RATE if qty >= DISCOUNT_MIN_QTY else 0
        orders.append({"qty": qty, "orig": orig, "disc": disc, "final": orig - disc,
                       "pkg": "5-litre" if i < 3 else "19-litre"})
    tq = sum(o["qty"] for o in orders)
    to = sum(o["orig"] for o in orders)
    td = sum(o["disc"] for o in orders)
    tf = sum(o["final"] for o in orders)
    if tf < 15000:
        status = "LOW"
    elif tf < 30000:
        status = "NORMAL"
    else:
        status = "HIGH"
    return {"orders": orders, "tq": tq, "to": to, "td": td, "tf": tf, "status": status}


# ----------------------------------------------------------------------------
# Source helpers
# ----------------------------------------------------------------------------
def strip_comments_and_strings(src):
    pattern = re.compile(
        r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
    return pattern.sub(lambda m: '""' if m.group(0).startswith('"') else " ", src)


def neutralise_waits(src):
    """Remove calls that wait for a key press; the assignment takes no input."""
    src = re.sub(r"\b_?getche?\s*\(\s*\)", "0", src)
    src = re.sub(r'\bsystem\s*\(\s*"\s*pause\s*"\s*\)', "0", src, flags=re.I)
    return src


def is_relevant(src):
    """True if the code looks like the Water Refill Depot assignment.

    Relevant code mentions the topic (water, litre/liter, depot, refill, container)
    or uses both rates 70 and 180. Anything else is a file from another assignment.
    """
    if re.search(r"water|lit(?:re|er)|depot|refill|container", src, re.I):
        return True
    nums = set(re.findall(r"(?<![\w.])\d+(?![\w.])", strip_comments_and_strings(src)))
    return "70" in nums and "180" in nums


def fingerprint(src):
    code = strip_comments_and_strings(src)
    code = re.sub(r"\b\d+(\.\d+)?\b", "N", code)
    code = re.sub(r"\s+", "", code).lower()
    if len(code) < 80:
        return None
    return hashlib.sha1(code.encode("latin-1", "replace")).hexdigest()


def ids_in(text):
    found = [m.group(2) for m in ID_RE.finditer(text)]
    found += BARE_ID_RE.findall(text)
    return list(dict.fromkeys(found))


def id_from_path(rel_path):
    parts = re.split(r"[\\/]", rel_path)
    for part in reversed(parts):
        m = ID_RE.search(part)
        if m:
            return (m.group(1) + m.group(2)).upper(), m.group(2)
    for part in reversed(parts):
        m = BARE_ID_RE.search(part)
        if m:
            return m.group(1), m.group(1)
    return None, None


# ----------------------------------------------------------------------------
# Compile and run
# ----------------------------------------------------------------------------
def count_errors(log):
    return sum(1 for line in log.splitlines()
               if re.search(r":\s*(fatal )?error:", line) or "undefined reference" in line)


def compile_source(gpp, src_path, exe_path, header_path):
    """Try Dev-C++ default flags first, then C++11. Keep the attempt with fewest errors."""
    best = None
    for flags in ([], ["-std=gnu++11"]):
        if os.path.exists(exe_path):
            os.remove(exe_path)
        cmd = [gpp, "-include", header_path, *flags, "-fmax-errors=100", "-w",
               src_path, "-o", exe_path]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=COMPILE_TIMEOUT,
                               cwd=os.path.dirname(src_path))
            log = (p.stdout + p.stderr).decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            log = "error: compiler timed out"
        ok = os.path.exists(exe_path)
        n = 0 if ok else max(1, count_errors(log))
        attempt = (n, ok, log, flags)
        if best is None or n < best[0]:
            best = attempt
        if ok:
            break
    n, ok, log, flags = best
    if not ok and os.path.exists(exe_path):
        os.remove(exe_path)
    return ok, n, log


def kill_tree(pid):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                   capture_output=True)


def run_program(exe_path, workdir):
    out_path = os.path.join(workdir, "__stdout.txt")
    timed_out = False
    with open(out_path, "wb") as out:
        p = subprocess.Popen([exe_path], stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.STDOUT, cwd=workdir)
        try:
            p.wait(timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_tree(p.pid)
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    with open(out_path, "rb") as f:
        data = f.read(200_000)
    return data.decode("utf-8", "replace"), timed_out


# ----------------------------------------------------------------------------
# Output scoring
# ----------------------------------------------------------------------------
def output_numbers(text):
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return Counter(round(float(x), 2) for x in NUM_RE.findall(text))


def find_status(text):
    hits = []
    for line in text.splitlines():
        low = line.lower()
        if "sale" in low or "status" in low:
            hits += re.findall(r"\b(low|normal|high)\b", low)
    return hits[-1].upper() if hits else None


def names_in(src):
    """Student names hard-coded in the source, e.g. string name = "Ali Khan";"""
    found = re.findall(r'\w*name\w*\s*(?:\[\s*\d*\s*\])?\s*=\s*"([^"\n]{2,60})"', src, re.I)
    found += re.findall(r'\w*name\w*\s*(?:\[\s*\d*\s*\])?\s*\(\s*"([^"\n]{2,60})"\s*\)', src, re.I)
    return [n.strip() for n in found if re.search(r"[A-Za-z]{2,}", n)]


def score_output(text, cand_id, own_id, names=()):
    exp = expected_for(cand_id)
    # Remove the ID itself so its digits are not counted as values.
    body = re.sub(r"\d{9}", " ", text)
    nums = output_numbers(body)
    issues = []

    def take(v):
        k = round(float(v), 2)
        if nums[k] > 0:
            nums[k] -= 1
            return True
        return False

    # Student information (2)
    s_info = 0
    shown_ids = set(BARE_ID_RE.findall(text))
    if cand_id in shown_ids or (own_id and own_id in shown_ids):
        s_info += 1
    else:
        issues.append("Student ID not displayed")
    low = text.lower()
    if re.search(r"name\s*[:=\-]?\s*[A-Za-z]{2,}", text, re.I) or any(n.lower() in low for n in names):
        s_info += 1
    else:
        issues.append("Student name not displayed")

    # Transactions (10): 0.5 per value per order
    s_orders = 0.0
    bad_orders = []
    for i, o in enumerate(exp["orders"], 1):
        got = 0
        q = take(o["qty"])
        orig = take(o["orig"])
        if o["disc"] == 0:
            d = take(0) or (orig and nums[round(float(o["final"]), 2)] > 0)
        else:
            d = take(o["disc"])
        f = take(o["final"])
        got = sum([q, orig, d, f])
        s_orders += 0.5 * got
        if got < 4:
            bad_orders.append(str(i))
    if bad_orders:
        issues.append("Incorrect/missing values for order(s) " + ", ".join(bad_orders))

    # Totals (3 + 3)
    s_t1 = 0.0
    s_t2 = 0.0
    for key, label, bucket in (("tq", "Total containers", 1), ("to", "Total original charges", 1),
                               ("td", "Total discount", 2), ("tf", "Final amount collected", 2)):
        if take(exp[key]):
            if bucket == 1:
                s_t1 += 1.5
            else:
                s_t2 += 1.5
        else:
            issues.append(label + " incorrect/missing")

    # Status (2)
    status = find_status(text)
    s_status = 2 if status == exp["status"] else 0
    if not s_status:
        issues.append("Sales status " + ("missing" if status is None else "incorrect"))

    total = s_info + s_orders + s_t1 + s_t2 + s_status
    breakdown = (f"Info {s_info}/2; Orders {s_orders:g}/10; Totals(qty,orig) {s_t1:g}/3; "
                 f"Totals(disc,final) {s_t2:g}/3; Status {s_status}/2")
    return total, breakdown, issues, exp, s_orders + s_t1 + s_t2


# ----------------------------------------------------------------------------
# One submission
# ----------------------------------------------------------------------------
def extract_archive(path, dest, unrar):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".zip":
            with zipfile.ZipFile(path) as z:
                z.extractall(dest)
            return True
        if unrar:
            if unrar.lower().endswith("7z.exe"):
                cmd = [unrar, "x", "-y", f"-o{dest}", path]
            else:
                cmd = [unrar, "x", "-y", "-inul", path, dest + os.sep]
            subprocess.run(cmd, capture_output=True, timeout=60)
            return True
    except Exception:
        pass
    return False


def grade_one(path, rel, ctx):
    r = {"file": rel, "student_id": "", "marks": 0, "comments": "", "needs_review": "",
         "review_reasons": "", "compile_errors": "", "breakdown": "", "id_used": "",
         "_fp": None, "_log": [], "_detail": None}
    reasons = []
    log = r["_log"]
    full_id, own_id = id_from_path(rel)
    r["student_id"] = full_id or ""
    if not own_id:
        reasons.append("could not read student ID from file name")

    work = tempfile.mkdtemp(prefix="g_", dir=ctx["tmp"])
    try:
        ext = os.path.splitext(path)[1].lower()
        src_path = None
        inside = None
        if ext == ".cpp":
            src_path = path
        elif ext in ARCHIVE_EXTS:
            xdir = os.path.join(work, "x")
            os.makedirs(xdir)
            if not extract_archive(path, xdir, ctx["unrar"]):
                reasons.append("could not extract archive")
            cpps = [os.path.join(d, f) for d, _, fs in os.walk(xdir) for f in fs
                    if f.lower().endswith(".cpp")]
            inside = sorted({os.path.splitext(f)[1].lower() for _, _, fs in os.walk(xdir) for f in fs})
            if cpps:
                cpps.sort(key=os.path.getsize, reverse=True)
                src_path = cpps[0]
                log.append(f"Archive: graded {os.path.relpath(src_path, xdir)}")
                if len(cpps) > 1:
                    reasons.append(f"archive has {len(cpps)} .cpp files; graded the largest")
        if not src_path:
            r["comments"] = format_comment(ext, inside)
            r["breakdown"] = f"Invalid format: {describe_ext(ext)}"
            if ext in ARCHIVE_EXTS and "could not extract archive" in reasons:
                r["needs_review"] = "YES"
            r["review_reasons"] = "; ".join(reasons)
            return r

        raw = open(src_path, "rb").read()
        src = raw.decode("latin-1")
        if not src.strip():
            r["comments"] = "File is empty."
            r["needs_review"] = "YES"
            r["review_reasons"] = "; ".join(reasons + ["empty file"])
            return r
        r["_fp"] = fingerprint(src)
        try:
            shown = raw.decode("utf-8")
        except UnicodeDecodeError:
            shown = src
        detail = r["_detail"] = {"source": shown, "source_name": os.path.basename(src_path),
                                 "compiler": "", "output": None, "expected": None}

        if not is_relevant(src):
            detail["skipped"] = "wrong file"
            r["marks"] = 0
            r["comments"] = COMMENT_WRONG_FILE
            r["breakdown"] = "Wrong file"
            r["needs_review"] = "YES"
            r["review_reasons"] = "; ".join(reasons + ["wrong file: code is not for this assignment (confirm)"])
            return r

        code = strip_comments_and_strings(src)
        notes = []
        if re.search(r"\b(printf|scanf)\s*\(", code):
            notes.append("printf/scanf used (not allowed)")
        if not re.search(r"\b(for|while)\b", code):
            notes.append("no loop used")
        if "%" not in code or "/" not in code:
            notes.append("% and / not both used for digit extraction")
        if not re.search(r"\bif\b", code):
            notes.append("no if/else used")

        src_file = os.path.join(work, "main.cpp")
        with open(src_file, "wb") as f:
            f.write(neutralise_waits(src).encode("latin-1"))
        exe = os.path.join(work, "main.exe")
        ok, n_err, clog = compile_source(ctx["gpp"], src_file, exe, ctx["header"])
        # Show the student's file name instead of the temporary path.
        for p in (src_file, src_file.replace("\\", "/")):
            clog = clog.replace(p, detail["source_name"])
        clog = re.sub(r"[^\n]*grader_unbuf\.h[^\n]*\n?", "", clog)
        detail["compiler"] = clog.strip()
        log.append("=== COMPILER OUTPUT ===\n" + (clog.strip() or "(none)"))

        if not ok:
            r["compile_errors"] = n_err
            if n_err > MANY_ERRORS_THRESHOLD:
                marks = MANY_ERRORS_MARKS
            else:
                marks = max(0, TOTAL_MARKS - COMPILE_ERROR_PENALTY * n_err)
            r["marks"] = marks
            r["comments"] = COMMENT_COMPILE
            r["breakdown"] = f"{n_err} compile error(s)"
            reasons.append("compile errors: check code is relevant to the assignment")
            r["needs_review"] = "YES"
            r["review_reasons"] = "; ".join(reasons + notes)
            return r
        r["compile_errors"] = 0

        out, timed_out = run_program(exe, work)
        detail["output"] = out
        log.append("=== PROGRAM OUTPUT ===\n" + out)
        if timed_out:
            reasons.append(f"program did not finish within {RUN_TIMEOUT}s (graded partial output)")

        cands = list(dict.fromkeys(([own_id] if own_id else []) + ids_in(src) + ids_in(out)
                                   + sorted(GENERIC_IDS)))
        names = names_in(src)
        # The student's own ID is used unless another ID explains more of the
        # computed values (orders and totals). Name, ID and status alone are not
        # evidence: a status like HIGH SALES can match any ID by chance.
        best = None
        for c in cands:
            res = score_output(out, c, own_id, names)
            if best is None or res[4] > best[1][4]:
                best = (c, res)
        cand, (score, breakdown, issues, exp, _) = best
        r["id_used"] = cand

        deductions = 0
        comments = []
        if own_id and cand != own_id:
            deductions += GENERIC_ID_PENALTY
            comments.append(COMMENT_GENERIC_ID)
        elif not own_id and (cand in GENERIC_IDS):
            deductions += GENERIC_ID_PENALTY
            comments.append(COMMENT_GENERIC_ID)
        marks = max(0.0, score - deductions)
        r["marks"] = int(marks) if marks == int(marks) else marks
        r["breakdown"] = breakdown + (f"; -{deductions} ID" if deductions else "")
        comments += issues
        if notes:
            comments += [n[0].upper() + n[1:] for n in notes if n.startswith("printf")]
            reasons += notes
        if score == 0:
            reasons.append("output matched nothing: check manually")
        if not comments:
            comments = ["Excellent work."]
        r["comments"] = " ".join(c if c.endswith(".") else c + "." for c in comments)

        e = exp
        detail["expected"] = {"id": cand, "orders": e["orders"], "tq": e["tq"], "to": e["to"],
                              "td": e["td"], "tf": e["tf"], "status": e["status"] + " SALES"}
        log.append(f"=== EXPECTED (ID digits {cand}) ===\n" + "\n".join(
            f"Order {i}: qty {o['qty']}  {o['pkg']}  orig {o['orig']:g}  disc {o['disc']:g}  final {o['final']:g}"
            for i, o in enumerate(e["orders"], 1))
            + f"\nTotals: qty {e['tq']}  orig {e['to']:g}  disc {e['td']:g}  final {e['tf']:g}  status {e['status']} SALES")
        if reasons:
            r["needs_review"] = "YES"
        r["review_reasons"] = "; ".join(reasons)
        return r
    except Exception as ex:  # never let one bad file stop the batch
        r["needs_review"] = "YES"
        r["review_reasons"] = "; ".join(reasons + [f"grader error: {ex!r}"])
        return r
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
DEFAULT_JOBS = max(1, (os.cpu_count() or 4) - 2)
CSV_COLUMNS = ["student_id", "file", "marks", "comments", "needs_review", "review_reasons",
               "compile_errors", "id_used", "breakdown"]


def log_name(r):
    return re.sub(r"[^\w.-]", "_", r["student_id"] or r["file"]) + ".txt"


def grade_folder(root, out_dir, jobs=DEFAULT_JOBS, gpp=None, progress=None):
    """Grade every file under `root`. Writes results.csv and logs/ into `out_dir`.

    `progress(done, total)` is called as submissions finish. Returns the result rows.
    """
    logs_dir = os.path.join(out_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="cs201p_grader_")
    header = os.path.join(tmp, "grader_unbuf.h")
    with open(header, "w") as f:
        f.write(UNBUF_HEADER)
    ctx = {"gpp": find_gpp(gpp), "unrar": find_unrar(), "tmp": tmp, "header": header}

    files = sorted(os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs)
    if progress:
        progress(0, len(files))

    results = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futs = {pool.submit(grade_one, p, os.path.relpath(p, root), ctx): p for p in files}
        for i, fut in enumerate(as_completed(futs), 1):
            results.append(fut.result())
            if progress:
                progress(i, len(files))
    shutil.rmtree(tmp, ignore_errors=True)

    # Possible copying: identical code structure (ignoring comments, strings, numbers, spacing).
    groups = defaultdict(list)
    for r in results:
        if r["_fp"]:
            groups[r["_fp"]].append(r)
    for g in groups.values():
        if len(g) > 1:
            for r in g:
                others = [o["student_id"] or o["file"] for o in g if o is not r]
                r["needs_review"] = "YES"
                r["review_reasons"] = "; ".join(filter(None, [
                    r["review_reasons"], "possible copy: same code as " + ", ".join(others[:10])
                    + (f" (+{len(others) - 10} more)" if len(others) > 10 else "")]))

    # Several submissions for one student.
    by_id = defaultdict(list)
    for r in results:
        if r["student_id"]:
            by_id[r["student_id"]].append(r)
    for rs in by_id.values():
        if len(rs) > 1:
            for r in rs:
                r["needs_review"] = "YES"
                r["review_reasons"] = "; ".join(filter(None, [r["review_reasons"],
                                                              f"{len(rs)} submissions for this ID"]))

    results.sort(key=lambda r: (r["student_id"] or "~", r["file"]))
    for r in results:
        r["log"] = log_name(r)
        with open(os.path.join(logs_dir, r["log"]), "a", encoding="utf-8") as f:
            f.write(f"File: {r['file']}\nMarks: {r['marks']}/{TOTAL_MARKS}\n"
                    f"Breakdown: {r['breakdown']}\nComments: {r['comments']}\n"
                    f"Review: {r['review_reasons'] or '-'}\n\n" + "\n\n".join(r["_log"]) + "\n\n")

    with open(os.path.join(out_dir, "results.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(results)
    import xlsx
    with open(os.path.join(out_dir, "results.xlsx"), "wb") as f:
        f.write(xlsx.build_xlsx([{
            "name": "Marks",
            "header": ["ID", "Marks", "Comments", "Needs review", "Review reasons", "Compile errors",
                       "ID used", "Breakdown", "File"],
            "rows": [[r["student_id"] or r["file"], r["marks"], r["comments"], r["needs_review"],
                      r["review_reasons"], r["compile_errors"], r["id_used"], r["breakdown"], r["file"]]
                     for r in results],
            "widths": [16, 8, 60, 13, 50, 14, 12, 60, 40],
            "wrap": [2, 4],
        }]))
    # Per-submission details (source code, compiler output, program output, expected values)
    details_dir = os.path.join(out_dir, "details")
    os.makedirs(details_dir, exist_ok=True)
    for i, r in enumerate(results):
        r["detail"] = f"{i:05d}.json"
        with open(os.path.join(details_dir, r["detail"]), "w", encoding="utf-8") as f:
            json.dump(r["_detail"] or {}, f, ensure_ascii=False)
    for r in results:
        r.pop("_log", None)
        r.pop("_fp", None)
        r.pop("_detail", None)
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("submissions", help="folder containing the downloaded submissions")
    ap.add_argument("-o", "--out", default="grading_output", help="output folder (default: grading_output)")
    ap.add_argument("-j", "--jobs", type=int, default=DEFAULT_JOBS, help="parallel workers")
    ap.add_argument("--gpp", help="path to g++.exe (default: Dev-C++'s compiler)")
    args = ap.parse_args()

    root = os.path.abspath(args.submissions)
    if not os.path.isdir(root):
        sys.exit(f"ERROR: {root} is not a folder")
    out_dir = os.path.abspath(args.out)
    print(f"Compiler: {find_gpp(args.gpp)}")
    print(f"Archive tool: {find_unrar() or 'none (only .zip archives can be opened)'}")

    def progress(done, total):
        if done == 0:
            print(f"Grading {total} submission(s) with {args.jobs} worker(s)...")
        elif done % 25 == 0 or done == total:
            print(f"  {done}/{total} done")

    results = grade_folder(root, out_dir, args.jobs, args.gpp, progress)
    csv_path = os.path.join(out_dir, "results.csv")
    logs_dir = os.path.join(out_dir, "logs")
    marks = [float(r["marks"]) for r in results]
    dist = Counter(int(m) for m in marks)
    flagged = sum(1 for r in results if r["needs_review"])
    print(f"\nResults: {csv_path}")
    print(f"Logs:    {logs_dir}")
    if marks:
        print(f"Average: {sum(marks) / len(marks):.2f}/{TOTAL_MARKS}   "
              f"Full marks: {sum(1 for m in marks if m == TOTAL_MARKS)}   "
              f"Needs review: {flagged}")
        print("Distribution: " + "  ".join(f"{k}:{dist[k]}" for k in sorted(dist, reverse=True)))


if __name__ == "__main__":
    main()
