# Scholarship Finder (DL_Group6)

Course: Data Literacy Foundations (2026 Fall), Final Project
Team 6: Song Jeonghoo (20260117), Kim Gyubin (20260058), Song Eunyul (20260702), Jeong Minkyeong (20260328)

**Deployed service:** [Vercel URL to be added after deployment]

A student enters school type, semester, major field and province of residence. The site filters the national student-aid catalog (1,944 programs, KOSAF) and lists the programs they can apply for, with application status, amount, GPA and income conditions, and the official link.

Pipeline: **data collection → data processing → data analysis → web service**

```
data/scholarship_20261110.csv ─┐
data/sigungu_to_sido.csv ──────┴─> preprocess/build_programs.py ─┬─> web/programs.json ──> web/index.html (browser)
                                                                 └─> analysis/final_analysis.py ──> outputs/final/
```

## Repository layout

```
README.md
requirements.txt
data/
  scholarship_20261110.csv     # KOSAF dataset (data.go.kr/data/15028252), file version 2026-11-10, CP949
  sigungu_to_sido.csv          # district -> province lookup built from the EV charger dataset (Task 1)
preprocess/
  build_programs.py            # data processing: split glued values, 3-state criteria, region tagging,
                               # amounts, link repair; exports web/programs.json
analysis/
  final_analysis.py            # data analysis: all tables and figures of the final report and slides
outputs/
  final/                       # written by final_analysis.py (CSV tables + PNG figures)
  *.csv, fig1_*.png            # Task 1 outputs (written by data_exploration.ipynb)
web/
  index.html                   # the web service (HTML + JavaScript, no server needed)
  programs.json                # processed data, one program per line (written by build_programs.py)
data_exploration.ipynb         # Task 1 data exploration notebook
Task1_Report.pdf / .docx       # Task 1 report
```

## Datasets

| | Main dataset | Auxiliary dataset |
|---|---|---|
| Name | 한국장학재단_학자금지원정보(대학생) | 한국환경공단_전기차 충전소 위치 및 운영정보 |
| Provider | Korea Student Aid Foundation (KOSAF) | Korea Environment Corporation |
| Page | https://www.data.go.kr/data/15028252/fileData.do | data.go.kr (current API: https://www.data.go.kr/data/15156662/openapi.do) |
| Version | 2026-11-10 | 2022-10-27 |
| Size | 1,944 rows × 22 columns | 190,498 rows × 14 columns (not committed, 40 MB) |
| Used for | every feature of the service | only the district → province lookup in `data/sigungu_to_sido.csv` |

## How to run

Requires Python 3.10+.

```bash
git clone https://github.com/Gyubin0521/DL_Group6.git
cd DL_Group6
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python preprocess/build_programs.py    # 1) processing -> web/programs.json
python analysis/final_analysis.py      # 2) analysis   -> outputs/final/
```

Expected output of step 1:

```
1944 programs -> web/programs.json
leftover text after splitting: {'school_type': 0, 'grade_level': 0, 'major_field': 0}
region status: {'r': 1113, 'n': 697, 'u': 134}
links repaired: 157 | no link: 50
```

To view the site locally (it loads `programs.json`, so open it through a local server, not by double-clicking):

```bash
cd web
python -m http.server 8000             # then open http://localhost:8000
```

To use a newer monthly file, download it from the KOSAF page above, save it as `data/scholarship_20261110.csv` (or change `SCHOLARSHIP_CSV` in `preprocess/build_programs.py`), and run both steps again. `REF_DATE` in `analysis/final_analysis.py` sets the date used for "open on" figures.

## Deploying on Vercel

The site is static (two files in `web/`).

1. Push this repository to GitHub.
2. On vercel.com: **Add New → Project → Import** `DL_Group6`.
3. Set **Root Directory** to `web`, **Framework Preset** to `Other`, leave the build command empty.
4. **Deploy**, then copy the `*.vercel.app` URL into this README, the slides and the report.

## Processing steps (preprocess/build_programs.py)

| Function | What it does | Result |
|---|---|---|
| `load_raw` | reads the CP949 CSV, renames the 22 columns to English | 1,944 rows |
| `split_tokens` | splits glued values such as `4년제(5~6년제포함)전문대(2~3년제)` using a fixed vocabulary, longest first | school type 59 → 11 values, semester 99 → 14, major 44 → 10, 0 leftover |
| `criterion_status` | `해당없음` → none, `기관확인필요` / see-attachment → not in data, other text → stated | e.g. selection method missing for 34.8% |
| `find_regions` | 17 province regexes + 199-entry district lookup + `경기도 광주` exception + fallback to the organization name | 1,113 region-tied, 697 nationwide, 134 unclear |
| `extract_amount` | first `N만원` in the support text | found for 86.4%, median 200 (10,000 KRW) |
| `fix_url` | restores a missing `?`, `://`, `.kr`, scheme; punycode for Korean domains | 157 links repaired, 50 without a link |
| `export_json` | keeps 24 fields, one program per line | `web/programs.json`, about 2 MB |

## Analysis outputs (outputs/final/)

| File | Content |
|---|---|
| `fig_a_start_month.png`, `table_timing.csv` | start month of every program; open / upcoming / closed on 2026-11-10 |
| `fig_b_criteria_status.png`, `table_criteria_status.csv` | none / stated / not-in-data shares for six criteria |
| `table_aid_type.csv` | programs and conditions by aid type |
| `fig_d_matches_by_province.png`, `table_matches_by_province.csv` | the same student profile in all 17 provinces |
| `fig_e_funnel.png`, `table_funnel_jeonnam.csv` | 1,944 → 1,532 → 597 → 22 for a Jeonnam engineering student |
| `table_example_students.csv` | the three example students used to verify the website |
| `table_amounts.csv` | amount coverage, median and quartiles |

## Website logic (web/index.html)

- Loads `programs.json` with a progress line, then everything runs in the browser.
- Matching: a program passes when the student's school type, semester and major are in its sets or the set says `제한없음` / `해당없음`; it is shown when it is nationwide or tagged with the student's province. Region-unclear programs are counted separately and can be included with a checkbox.
- Status against a reference date: open, upcoming, or closed with the next expected opening (`nextOpen`). Sorted open → upcoming → closed.
- Filters: search, aid type, no GPA requirement, no income requirement, hide closed, include region unclear. Sort by date, amount or organization.
- Verified: with the reference date 2026-11-10 the site gives the same numbers as `analysis/final_analysis.py` for the three example students (597 / 323 / 228 matches).

## License and data use

Both datasets come from data.go.kr. The KOSAF dataset has no restriction on use (이용허락범위 제한 없음). Program details can change; the site tells users to confirm on each organization's official notice.
