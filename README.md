# cs201p_grader

Auto-grader for **CS201P – Introduction to Programming (Practical), Assignment No. 1, Fall 2026**.

It compiles and runs every student `.cpp` file, compares the output with the correct values for that student's own VU ID, and applies the official marking scheme. You get an Excel file of marks and comments, plus a list of submissions that need a human to look at them.

## Quick start (web page)

Requirements: Windows, Python 3.8+ and Dev-C++ (its bundled TDM-GCC 4.9.2 compiler is used by default). WinRAR or 7-Zip is needed only to open `.rar` / `.7z` submissions. No Python packages need to be installed.

1. Double-click **`start_grader.bat`** (or run `python app.py`). The page opens at http://127.0.0.1:8765. Keep the black window open while you work.
2. Drop the WinRAR `.rar` (or `.zip`) of all submissions onto the page and click **Evaluate all files**. A progress bar shows how many are done.
3. When grading finishes you get:
   - **Summary tiles:** submissions, average, median, highest/lowest, compile errors, needs review, possible copies, edited by you
   - **Marks-wise statistics:** colour-coded bands (below 10, 10–14.5, 15–19.5, full marks), a chart of students at each mark, and a marks table with count, % and how many scored at or above each mark
   - **Rubric section averages:** how students did on each part of the rubric, plus the most common problems
   - **Results table:** student ID, marks and comments. Change any mark or comment, then click **💾 Save** on that row (or press **Enter** in the marks box). Unsaved rows are highlighted and marked "● not saved". **💾 Save all changes** in the toolbar saves every unsaved row at once. The original auto mark stays visible next to your edit, and the page warns you before you leave or download with unsaved changes.
   - **👁 Code & output** on each row opens the submission:
     - **Source code** with line numbers and syntax colours; lines with compile errors are highlighted in red with the error message underneath
     - **Program output** in a console view; numbers that match the expected answers are highlighted
     - **Compiler** messages
     - **Expected vs output**, showing which values the program got right (✓) and wrong (✗)

     You can edit the marks and comment there, and step through students with **Prev / Next**.

   Click any tile, band, chart bar, table row or problem to list just those students.
4. Click **⬇ Download Excel (ID, Marks, Comments)** to get the final marks file (`.xlsx`). It has two sheets: **Marks** (ID, Marks, Comments) and **Marks-wise stats** (students at each mark, %, at-or-above counts, average, median, highest, lowest). **Full Excel** adds auto marks, edited flag, review reasons, compile errors, breakdown and the submitted file type (`.cpp`, *image (.png)*, *Dev-C++ project file (.dev)*, …) to the Marks sheet.

Use the filter to work through *Needs review*, *Compile errors*, *Possible copy* and so on. Runs are saved under `grading_output/web/`. Pick an earlier run from **Saved runs**, and your edits are still there after a restart.

Everything runs on your PC; nothing is uploaded to the internet.

## Command line

1. Download all submissions from the LMS into a folder, e.g. `submissions/`. Each file name must contain the student's VU ID (`BC123456789.cpp`, `bc123456789_assignment.cpp`, or a folder named after the ID all work).
2. Run:

   ```
   python grader.py submissions
   ```

3. Open `grading_output/results.xlsx` in Excel (`results.csv` is also written).

About 1800 submissions take a few minutes. They run in parallel; set the worker count with `-j`.

| Option | Meaning |
| --- | --- |
| `-o DIR` | Output folder (default `grading_output`) |
| `-j N` | Parallel workers (default: CPU cores − 2) |
| `--gpp PATH` | Use a different `g++.exe` |

`submissions/` and `grading_output/` are git-ignored so student data is never committed.

### Output

`results.xlsx` / `results.csv` have one row per submission:

| Column | Meaning |
| --- | --- |
| `student_id` | ID read from the file name |
| `marks` | Marks out of 20 |
| `comments` | Comment to paste into the LMS, using the marking scheme's wording |
| `needs_review` | `YES` if a human should check the submission |
| `review_reasons` | Why it was flagged |
| `compile_errors` | Number of compile-time errors |
| `id_used` | The ID whose digits the program actually computed with |
| `breakdown` | Marks per rubric section |

`grading_output/logs/<ID>.txt` holds the compiler output, the program's output and the expected values for each student. Open it when checking a flagged submission.

### How it grades

- **Format:** `.cpp` is graded. A `.zip`/`.rar`/`.7z` is opened, and the `.cpp` inside it is graded. Anything else gets 0, and the comment says what was submitted:
  - *Invalid format: submitted an image (.jpg) instead of a .cpp file.*
  - Named types: Word document, PDF document, image (`.jpg`, `.png`, …), text file, HTML file, Dev-C++ project/layout file (`.dev`, `.layout`), Code::Blocks or Visual Studio project file, compiled program (`.exe`), object file, header file, C source file (`.c`), PowerPoint and Excel files. Any other type is named by its extension, e.g. *a .xyz file*.
  - An archive with no `.cpp` lists what was inside: *Invalid format: submitted a ZIP archive (.zip) containing a Dev-C++ project file (.dev) and a Dev-C++ layout file (.layout) but no .cpp file. Only .cpp files are accepted.*
- **Compiling:** first with Dev-C++'s default settings, then retried with `-std=gnu++11`; the attempt with fewer errors counts. Each error costs 2 marks. More than 7 errors gives 5 marks. All compile-error cases are flagged so you can confirm the code is relevant to the assignment.
- **Running:** `getch()` and `system("pause")` calls are removed before compiling so programs don't wait for a key press. Each program gets 10 seconds to finish.
- **Output:** the numbers in the program's output are checked against the expected values for the student's ID. Layout and spacing don't matter.
  - Name and ID shown: 2 marks
  - Each order's quantity, original charge, discount and final charge: 0.5 each, 10 in total
  - Total containers and total original charges: 1.5 each
  - Total discount and final amount: 1.5 each
  - Sales status: 2 marks
- **Generic ID:** if the output only matches the example ID (`123456789`) or someone else's ID, 2 marks are deducted with the comment *Student own id is not mentioned/ not used in computation.*

Flagged for review (no automatic deduction):

- `printf`/`scanf` used. The handout says marks will be deducted but doesn't say how many.
- No loop, no `if`, or `%` and `/` not both used.
- A program that times out, or output that matches nothing.
- Archives with several `.cpp` files.
- More than one submission for the same ID.
- **Possible copying:** submissions whose code is identical once comments, strings, numbers and spacing are ignored.

### Testing the grader

```
python tests/run_tests.py
```

This builds sample submissions from [solution/solution.cpp](solution/solution.cpp) and checks that each one gets the marks the rubric gives. The samples cover a correct answer, the generic ID, 1 compile error, many compile errors, wrong formats (`.pdf`, `.png`, `.dev`, a `.zip` of Dev-C++ project files with no `.cpp`), `getch`/`pause`, a wrong discount rule, a `.zip` and a wrong status.

## Contents

| File | What it is |
| --- | --- |
| [start_grader.bat](start_grader.bat) | Double-click to start the web page |
| [app.py](app.py) | Local web server for the page |
| [web/index.html](web/index.html) | The page: upload, stats, editable results, Excel export |
| [xlsx.py](xlsx.py) | Writes the Excel file (no extra packages needed) |
| [grader.py](grader.py) | The auto-grader (also usable from the command line) |
| [solution/solution.cpp](solution/solution.cpp) | Reference solution |
| [tests/run_tests.py](tests/run_tests.py) | Self-test for the grader |
| [Fall 2026_CS201P_1.docx](Fall%202026_CS201P_1.docx) | The assignment handout: problem statement, requirements and expected output |
| [CS201P Assignment No.1 Marking Scheme 1.docx](CS201P%20Assignment%20No.1%20Marking%20Scheme%201.docx) | The marking rubric and the rules for deductions |

## The assignment in brief

- **Total marks:** 20
- **Due date:** November 06, 2026
- **Submission:** a single `.cpp` file. Any other format gets zero marks.
- **Recommended IDE:** Dev C++
- **Syllabus:** lectures 1–9 (variables, constants, data types, arithmetic operators, conditionals, output and loops)

Students write a **Community Water Refill Depot billing system** with no user input:

1. **Student info:** hard-code the student's full name and VU ID (e.g. `BC123456789`) and print both first.
2. **Transactions:** use `%` and `/` to pull out the last five digits of the ID's numeric part. Each digit × 10 is the container quantity for one of five orders.
   - Orders 1–3 are **5-litre** containers at **Rs. 70** each.
   - Orders 4–5 are **19-litre** containers at **Rs. 180** each.
3. **Discount:** 10% off any order of **50 or more** containers.
4. **Status** based on the final amount:
   - below Rs. 15,000 → `LOW SALES`
   - Rs. 15,000–29,999 → `NORMAL SALES`
   - Rs. 30,000 or more → `HIGH SALES`
5. **Daily summary:** total containers, total original charges, total discount, final amount collected and sales status.

The program must process the orders in a loop, use `if/else`, and compile as C++. Using `printf`/`scanf` loses marks.

### Worked example (ID `BC123456789`, digits 5 6 7 8 9)

| Order | Qty | Package | Original (Rs.) | Discount | Final (Rs.) |
| --- | --- | --- | --- | --- | --- |
| 1 | 50 | 5-Litre | 3500 | 350 | 3150 |
| 2 | 60 | 5-Litre | 4200 | 420 | 3780 |
| 3 | 70 | 5-Litre | 4900 | 490 | 4410 |
| 4 | 80 | 19-Litre | 14400 | 1440 | 12960 |
| 5 | 90 | 19-Litre | 16200 | 1620 | 14580 |

Summary: 350 containers · Rs. 43200 original · Rs. 4320 discount · **Rs. 38880 final** · `HIGH SALES`

Use this example to check a submission: swap in the student's own ID digits and the numbers should follow the same rules.

## Marking scheme (20 marks)

| Item | Marks |
| --- | --- |
| Student name and ID displayed | 2 |
| Five transaction rows (quantity, package, original, discount, final) | 10 |
| Total containers supplied and total original charges | 3 |
| Total discount and final amount collected | 3 |
| Sales status | 2 |

### Deductions and special cases

| Case | Result | Comment to give |
| --- | --- | --- |
| Generic ID (e.g. the example ID) used, or the student's own ID is missing or not used in the calculation | −2 marks (18/20 at most) | *Student own id is not mentioned / not used in computation.* |
| Compile-time errors | −2 marks per error. If there are **more than 7** errors and the code is relevant, award **5** marks. | *Compile time errors.* |
| Submitted as anything other than `.cpp` (`.doc`, `.pdf`, `.jpg`, …) | 0 marks | *Invalid format: submitted a PDF document (.pdf) instead of a .cpp file.* (names the actual file type) |
| Zip/rar archive | Check whether it contains a `.cpp` file and mark that file as usual | — |

The handout also gives zero credit for late, corrupt or copied submissions.

## Grading checklist

1. Check the file extension is `.cpp` (or that the archive contains one).
2. Compile it with a C++ compiler such as Dev C++ or `g++ submission.cpp -o submission`. Count any errors.
3. Check that the hard-coded ID is the student's own and that `%` and `/` are used to extract the digits.
4. Run it and compare the output to the expected values for that student's ID.
5. Award marks from the rubric, apply deductions, and add the standard comment.

## Contact

Questions about the assignment: CS201P@vu.edu.pk
