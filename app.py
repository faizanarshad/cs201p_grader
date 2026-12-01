"""
CS201P grader - local web app.

    python app.py            then open http://127.0.0.1:8765 (opens automatically)

Upload the WinRAR/zip archive of submissions, wait for grading, review and edit
marks, then export ID / Marks / Comments as CSV. Everything runs on this PC.
Runs are saved under grading_output/web/, so edits survive a restart.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import grader
import xlsx

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(HERE, "web")
JOBS_DIR = os.path.join(HERE, "grading_output", "web")
HOST, PORT = "127.0.0.1", 8765

STATUS = {}          # job id -> {"state", "done", "total", "message"}
LOCKS = {}           # job id -> threading.Lock (guards results.json)
GLOBAL_LOCK = threading.Lock()


# ----------------------------------------------------------------------------
# Job storage
# ----------------------------------------------------------------------------
def job_dir(jid):
    if not re.fullmatch(r"[\w-]+", jid or ""):
        raise ValueError("bad job id")
    return os.path.join(JOBS_DIR, jid)


def job_lock(jid):
    with GLOBAL_LOCK:
        return LOCKS.setdefault(jid, threading.Lock())


def load_rows(jid):
    path = os.path.join(job_dir(jid), "results.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_rows(jid, rows):
    path = os.path.join(job_dir(jid), "results.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    os.replace(tmp, path)


def job_status(jid):
    if jid in STATUS:
        return STATUS[jid]
    if os.path.exists(os.path.join(job_dir(jid), "results.json")):
        return {"state": "done", "done": 0, "total": 0, "message": ""}
    return {"state": "uploading", "done": 0, "total": 0, "message": ""}


def list_jobs():
    out = []
    if os.path.isdir(JOBS_DIR):
        for jid in sorted(os.listdir(JOBS_DIR), reverse=True):
            meta_path = os.path.join(JOBS_DIR, jid, "meta.json")
            if not os.path.exists(meta_path):
                continue
            meta = json.load(open(meta_path, encoding="utf-8"))
            meta["id"] = jid
            meta["state"] = job_status(jid)["state"]
            out.append(meta)
    return out


# ----------------------------------------------------------------------------
# Grading pipeline
# ----------------------------------------------------------------------------
def extract_upload(path, dest):
    """Extract an uploaded archive into dest. Plain files are copied as they are."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".zip":
        with zipfile.ZipFile(path) as z:
            z.extractall(dest)
    elif ext in (".rar", ".7z"):
        tool = grader.find_unrar()
        if not tool:
            raise RuntimeError("WinRAR / 7-Zip not found, so .rar files cannot be opened. "
                               "Install WinRAR or upload a .zip.")
        if tool.lower().endswith("7z.exe"):
            cmd = [tool, "x", "-y", f"-o{dest}", path]
        else:
            cmd = [tool, "x", "-y", "-inul", path, dest + os.sep]
        p = subprocess.run(cmd, capture_output=True, timeout=1800)
        if p.returncode not in (0, 1):     # 1 = warnings
            raise RuntimeError(f"Could not extract {os.path.basename(path)} (exit code {p.returncode}).")
    else:
        shutil.copy2(path, os.path.join(dest, os.path.basename(path)))


def run_job(jid):
    d = job_dir(jid)
    st = STATUS[jid] = {"state": "extracting", "done": 0, "total": 0, "message": "Extracting archive..."}
    try:
        uploads = os.path.join(d, "uploads")
        subs = os.path.join(d, "submissions")
        shutil.rmtree(subs, ignore_errors=True)
        os.makedirs(subs)
        for name in sorted(os.listdir(uploads)):
            path = os.path.join(uploads, name)
            if os.path.splitext(name)[1].lower() in grader.ARCHIVE_EXTS:
                target = os.path.join(subs, os.path.splitext(name)[0])
                os.makedirs(target, exist_ok=True)
                extract_upload(path, target)
            else:
                extract_upload(path, subs)

        def progress(done, total):
            st.update(state="grading", done=done, total=total,
                      message=f"Grading {done} of {total} submissions...")

        rows = grader.grade_folder(subs, os.path.join(d, "out"), progress=progress)
        for r in rows:
            r["auto_marks"] = r["marks"]
            r["auto_comments"] = r["comments"]
            r["edited"] = False
        with job_lock(jid):
            save_rows(jid, rows)
        meta_path = os.path.join(d, "meta.json")
        meta = json.load(open(meta_path, encoding="utf-8"))
        meta["count"] = len(rows)
        json.dump(meta, open(meta_path, "w", encoding="utf-8"))
        st.update(state="done", message=f"Graded {len(rows)} submissions.")
    except Exception as ex:
        traceback.print_exc()
        st.update(state="error", message=str(ex))


# ----------------------------------------------------------------------------
# Excel export
# ----------------------------------------------------------------------------
def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    return int(f) if f == int(f) else f


def file_type(path):
    """'.cpp', or a readable name such as 'image (.png)' or 'Dev-C++ project file (.dev)'."""
    ext = os.path.splitext(path)[1].lower()
    return ".cpp" if ext == ".cpp" else grader.describe_ext(ext)


def build_workbook(rows, full):
    """Sheet 1: marks (ID, Marks, Comments, plus extra columns when full). Sheet 2: marks-wise stats."""
    if full:
        marks_sheet = {
            "name": "Marks",
            "header": ["ID", "Marks", "Comments", "Auto marks", "Edited", "Needs review",
                       "Review reasons", "Compile errors", "Breakdown", "File type", "File"],
            "rows": [[r["student_id"] or r["file"], num(r["marks"]), r["comments"], num(r["auto_marks"]),
                      "YES" if r.get("edited") else "", r["needs_review"], r["review_reasons"],
                      num(r["compile_errors"]), r["breakdown"], file_type(r["file"]), r["file"]] for r in rows],
            "widths": [16, 8, 60, 11, 8, 13, 50, 14, 60, 28, 40],
            "wrap": [2, 6],
        }
    else:
        marks_sheet = {
            "name": "Marks",
            "header": ["ID", "Marks", "Comments"],
            "rows": [[r["student_id"] or r["file"], num(r["marks"]), r["comments"]] for r in rows],
            "widths": [16, 8, 80],
            "wrap": [2],
        }

    marks = [float(r["marks"]) for r in rows]
    n = len(marks)
    counts = {}
    for m in marks:
        counts[m] = counts.get(m, 0) + 1
    stats_rows, cum = [], 0
    for m in sorted(counts, reverse=True):
        cum += counts[m]
        stats_rows.append([num(m), counts[m], round(counts[m] / n * 100, 2), cum, round(cum / n * 100, 2)])
    if n:
        s = sorted(marks)
        median = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
        stats_rows += [[], ["Submissions", n], ["Average", round(sum(marks) / n, 2)],
                       ["Median", num(median)], ["Highest", num(s[-1])], ["Lowest", num(s[0])]]
    stats_sheet = {
        "name": "Marks-wise stats",
        "header": ["Marks", "Students", "% of students", "At or above (students)", "At or above (%)"],
        "rows": stats_rows,
        "widths": [14, 10, 14, 22, 16],
    }
    return xlsx.build_xlsx([marks_sheet, stats_sheet])


# ----------------------------------------------------------------------------
# HTTP
# ----------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):   # keep the console quiet
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def error(self, code, msg):
        self.send(code, {"error": msg})

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def route(self):
        u = urlparse(self.path)
        parts = [p for p in u.path.split("/") if p]
        return parts, parse_qs(u.query)

    # ------------------------------------------------------------------ GET
    def do_GET(self):
        parts, q = self.route()
        try:
            if not parts or parts == ["index.html"]:
                with open(os.path.join(WEB_DIR, "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html; charset=utf-8")
            if parts == ["api", "jobs"]:
                return self.send(200, list_jobs())
            if len(parts) >= 3 and parts[:2] == ["api", "jobs"]:
                jid = parts[2]
                d = job_dir(jid)
                if not os.path.isdir(d):
                    return self.error(404, "Run not found")
                if len(parts) == 3:
                    return self.send(200, job_status(jid))
                if parts[3] == "results":
                    rows = load_rows(jid)
                    return self.send(200, rows if rows is not None else [])
                if parts[3] == "log":
                    name = os.path.basename(q.get("name", [""])[0])
                    path = os.path.join(d, "out", "logs", name)
                    if not name or not os.path.exists(path):
                        return self.send(200, "No log for this submission.", "text/plain; charset=utf-8")
                    with open(path, encoding="utf-8", errors="replace") as f:
                        return self.send(200, f.read(), "text/plain; charset=utf-8")
                if parts[3] == "detail":
                    name = os.path.basename(q.get("name", [""])[0])
                    path = os.path.join(d, "out", "details", name)
                    if not name or not os.path.exists(path):
                        return self.send(200, {})
                    with open(path, encoding="utf-8") as f:
                        return self.send(200, f.read())
                if parts[3] == "export.xlsx":
                    return self.export(jid, full=q.get("full", ["0"])[0] == "1")
            self.error(404, "Not found")
        except Exception as ex:
            traceback.print_exc()
            self.error(500, str(ex))

    def export(self, jid, full):
        rows = load_rows(jid) or []
        name = f"cs201p_marks_{jid}{'_full' if full else ''}.xlsx"
        self.send(200, build_workbook(rows, full),
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                  {"Content-Disposition": f'attachment; filename="{name}"'})

    # ----------------------------------------------------------------- POST
    def do_POST(self):
        parts, q = self.route()
        try:
            if parts == ["api", "jobs"]:
                jid = time.strftime("%Y%m%d-%H%M%S")
                while os.path.exists(os.path.join(JOBS_DIR, jid)):
                    jid += "x"
                d = job_dir(jid)
                os.makedirs(os.path.join(d, "uploads"))
                body = self.read_json()
                json.dump({"created": time.strftime("%Y-%m-%d %H:%M"),
                           "files": body.get("files", []), "count": 0},
                          open(os.path.join(d, "meta.json"), "w", encoding="utf-8"))
                return self.send(200, {"id": jid})

            if len(parts) == 4 and parts[:2] == ["api", "jobs"]:
                jid, action = parts[2], parts[3]
                d = job_dir(jid)
                if not os.path.isdir(d):
                    return self.error(404, "Run not found")

                if action == "files":
                    name = os.path.basename(q.get("name", ["upload"])[0]).strip() or "upload"
                    remaining = int(self.headers.get("Content-Length") or 0)
                    with open(os.path.join(d, "uploads", name), "wb") as f:
                        while remaining > 0:
                            chunk = self.rfile.read(min(1 << 20, remaining))
                            if not chunk:
                                break
                            f.write(chunk)
                            remaining -= len(chunk)
                    return self.send(200, {"ok": True})

                if action == "start":
                    if job_status(jid)["state"] in ("extracting", "grading"):
                        return self.error(409, "Already running")
                    threading.Thread(target=run_job, args=(jid,), daemon=True).start()
                    return self.send(200, {"ok": True})

                if action == "row":
                    body = self.read_json()
                    with job_lock(jid):
                        rows = load_rows(jid) or []
                        idx = next((i for i, r in enumerate(rows) if r["file"] == body.get("file")), None)
                        if idx is None:
                            return self.error(404, "Row not found")
                        r = rows[idx]
                        if body.get("reset"):
                            r["marks"], r["comments"] = r["auto_marks"], r["auto_comments"]
                        else:
                            if "marks" in body:
                                m = float(body["marks"])
                                if not 0 <= m <= grader.TOTAL_MARKS:
                                    return self.error(400, f"Marks must be between 0 and {grader.TOTAL_MARKS}")
                                r["marks"] = int(m) if m == int(m) else m
                            if "comments" in body:
                                r["comments"] = str(body["comments"])[:2000]
                        r["edited"] = (float(r["marks"]) != float(r["auto_marks"])
                                       or r["comments"] != r["auto_comments"])
                        save_rows(jid, rows)
                    return self.send(200, r)
            self.error(404, "Not found")
        except Exception as ex:
            traceback.print_exc()
            self.error(500, str(ex))


def main():
    os.makedirs(JOBS_DIR, exist_ok=True)
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    url = f"http://{HOST}:{PORT}"
    print(f"CS201P grader running at {url}  (press Ctrl+C to stop)")
    print(f"Compiler: {grader.find_gpp()}")
    print(f"Archive tool: {grader.find_unrar() or 'none - only .zip uploads will work'}")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
