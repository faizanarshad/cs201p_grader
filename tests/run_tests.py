"""Builds sample submissions from the reference solution, grades them and checks the marks.

    python tests/run_tests.py
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SOLUTION = open(os.path.join(REPO, "solution", "solution.cpp"), encoding="utf-8").read()


def with_id(src, sid):
    return (src.replace('"BC123456789"', f'"{sid}"')
               .replace("123456789;", sid[2:] + ";")
               .replace('"Your Full Name"', '"Test Student"'))


# (file name, contents or None for binary, expected marks)
CASES = []
ok = with_id(SOLUTION, "BC230412345")                       # digits 1 2 3 4 5 (mostly no discount)
CASES.append(("BC230412345.cpp", ok, 20))
CASES.append(("BC230498765.cpp", SOLUTION, 18))             # generic example ID
CASES.append(("BC230411111.cpp",
              with_id(SOLUTION, "BC230411111").replace("totalQty += qty;", "totalQty += qty"), 18))
many = with_id(SOLUTION, "BC230422222")
for v in ["qty", "rate", "original", "discount", "finalCharge"]:
    many = many.replace(f"double {v} ", f"dbl {v} ").replace(f"int {v};", f"nt {v};")
many = many.replace("int qty", "nt qty")
CASES.append(("BC230422222.cpp", many, 5))
CASES.append(("BC230433333.pdf", "not a cpp", 0))
CASES.append(("BC230444444.png", "not a cpp", 0))
CASES.append(("BC230455555.dev", "[Project]", 0))
CASES.append(("BC230499999.zip", None, 0))                 # Dev-C++ project files only, no .cpp
waits = with_id(SOLUTION, "BC230456789").replace("#include <string>", "#include <string>\n#include <conio.h>\n#include <cstdlib>") \
    .replace("return 0;", 'system("pause");\n    getch();\n    return 0;')
CASES.append(("BC230456789.cpp", waits, 20))
# Discount given to every order. Digits 0 0 1 2 3: orders 3-5 lose discount+final (3 marks),
# total discount and final amount wrong (3 marks) -> 14.
wrong = with_id(SOLUTION, "BC230400123").replace("if (qty >= DISCOUNT_MIN_QTY)", "if (qty >= 0)")
CASES.append(("folder/BC230400123_assignment1.cpp", wrong, 14))
CASES.append(("BC230466666.zip", with_id(SOLUTION, "BC230466666"), 20))
CASES.append(("BC230488888.cpp", open(os.path.join(HERE, "wrong_assignment.cpp"), encoding="utf-8").read(), 0))
CASES.append(("BC230477777.cpp", with_id(SOLUTION, "BC230477777")
              .replace('status = "HIGH SALES"', 'status = "LOW SALES"'), 18))

# Exact comments expected for invalid-format submissions
COMMENTS = {
    "BC230433333.pdf": "Invalid format: submitted a PDF document (.pdf) instead of a .cpp file.",
    "BC230444444.png": "Invalid format: submitted an image (.png) instead of a .cpp file.",
    "BC230455555.dev": "Invalid format: submitted a Dev-C++ project file (.dev) instead of a .cpp file.",
    "BC230499999.zip": "Invalid format: submitted a ZIP archive (.zip) containing a Dev-C++ project file (.dev) "
                       "and a Dev-C++ layout file (.layout) but no .cpp file. Only .cpp files are accepted.",
}


def main():
    tmp = tempfile.mkdtemp()
    subs = os.path.join(tmp, "subs")
    for name, content, _ in CASES:
        path = os.path.join(subs, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if name.endswith(".zip") and content is None:
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("project/Project1.dev", "[Project]")
                z.writestr("project/Project1.layout", "[Editors]")
        elif name.endswith(".zip"):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("assignment/" + name.replace(".zip", ".cpp"), content)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
    out = os.path.join(tmp, "out")
    subprocess.run([sys.executable, os.path.join(REPO, "grader.py"), subs, "-o", out], check=True)
    rows = {r["file"].replace("\\", "/"): r for r in csv.DictReader(open(os.path.join(out, "results.csv"), encoding="utf-8-sig"))}
    failed = 0
    for name, _, want in CASES:
        r = rows[name]
        got = float(r["marks"])
        status = "PASS" if want is None or got == want else "FAIL"
        failed += status == "FAIL"
        if name in COMMENTS and r["comments"] != COMMENTS[name]:
            status = "FAIL"
            failed += 1
        print(f"{status}  {name:40} got {got:5g}  want {want if want is not None else '-':>3}  | {r['comments']} | {r['review_reasons']}")
    shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
