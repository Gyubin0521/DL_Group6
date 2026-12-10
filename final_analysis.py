"""Final-project analysis: every number, table and figure used in the slides and report.

Run from the repository root (after `pip install -r requirements.txt`):
    python analysis/final_analysis.py

Outputs go to outputs/final/.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "preprocess"))
from build_programs import VOCAB, process  # noqa: E402

OUT = ROOT / "outputs" / "final"
OUT.mkdir(parents=True, exist_ok=True)
REF_DATE = pd.Timestamp("2026-11-10")      # file version date
NAVY, GOLD, GREY, LIGHT = "#1d3557", "#e0a526", "#9aa5b1", "#d9dee4"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 150, "savefig.bbox": "tight"})

df = process()
N = len(df)
STATUS_EN = {"none": "No requirement", "spec": "Requirement stated", "unknown": "Not in data"}


def allows(s: set, value: str) -> bool:
    return value in s or "제한없음" in s or "해당없음" in s


def match(school: str, grade: str, major: str, province: str) -> dict:
    base = df[df["school_type_set"].apply(lambda s: allows(s, school))
              & df["grade_level_set"].apply(lambda s: allows(s, grade))
              & df["major_field_set"].apply(lambda s: allows(s, major))]
    in_region = (base["region_status"] == "n") | base["regions"].apply(lambda r: province in r)
    m = base[in_region]
    open_now = (m["apply_start"] <= REF_DATE) & (m["apply_end"] >= REF_DATE)
    return {"after school/semester/major": len(base), "matches": len(m),
            "own province only": int((m["region_status"] == "r").sum()),
            "open on 10 Nov": int(open_now.sum()),
            "upcoming": int((m["apply_start"] > REF_DATE).sum()),
            "region unclear": int((base["region_status"] == "u").sum()), "_rows": m}


# A. timing ------------------------------------------------------------------------
open_mask = (df["apply_start"] <= REF_DATE) & (df["apply_end"] >= REF_DATE)
upcoming_mask = df["apply_start"] > REF_DATE
window = (df["apply_end"] - df["apply_start"]).dt.days
month_counts = df["apply_start"].dt.month.value_counts().sort_index().reindex(range(1, 13), fill_value=0)
year_counts = df["apply_start"].dt.year.value_counts().sort_index()
timing = pd.DataFrame({
    "measure": ["open on 2026-11-10", "upcoming after 2026-11-10", "closed",
                "rounds starting in 2026", "rounds from 2022-2024",
                "median application window (days)", "busiest start month"],
    "value": [int(open_mask.sum()), int(upcoming_mask.sum()),
              int(N - open_mask.sum() - upcoming_mask.sum()),
              int(year_counts.get(2026, 0)), int(year_counts[year_counts.index <= 2024].sum()),
              int(window.median()), int(month_counts.idxmax())]})
timing.to_csv(OUT / "table_timing.csv", index=False)

fig, ax = plt.subplots(figsize=(8, 3.6))
months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
colors = [GOLD if m == month_counts.idxmax() else NAVY for m in month_counts.index]
bars = ax.bar(months, month_counts.values, color=colors)
ax.bar_label(bars, fontsize=9)
ax.set_ylabel("Programs")
ax.set_title(f"Most rounds open in {months[month_counts.idxmax() - 1]}; only "
             f"{int(open_mask.sum() + upcoming_mask.sum())} of {N:,} were open or upcoming on 10 Nov",
             loc="left", fontsize=12)
ax.spines["left"].set_visible(False)
ax.set_yticks([])
fig.savefig(OUT / "fig_a_start_month.png")
plt.close(fig)

# B. hidden missing values -----------------------------------------------------------
crit_cols = {"GPA": "gpa_criteria", "Income": "income_criteria", "Residency": "residency_criteria",
             "Selection method": "selection_method", "Recipients": "recipients",
             "Restrictions": "restrictions"}
crit = pd.DataFrame({label: df[col + "_status"].value_counts(normalize=True).reindex(
    ["none", "spec", "unknown"], fill_value=0) * 100 for label, col in crit_cols.items()}).T
crit.columns = [STATUS_EN[c] for c in crit.columns]
crit.round(1).to_csv(OUT / "table_criteria_status.csv")

fig, ax = plt.subplots(figsize=(8, 3.4))
left = pd.Series(0.0, index=crit.index)
for col, color in zip(crit.columns, [LIGHT, NAVY, GOLD]):
    ax.barh(crit.index, crit[col], left=left, color=color, label=col)
    for y, (l, v) in enumerate(zip(left, crit[col])):
        if v >= 6:
            ax.text(l + v / 2, y, f"{v:.0f}%", ha="center", va="center", fontsize=9,
                    color="white" if color != LIGHT else NAVY)
    left += crit[col]
ax.invert_yaxis()
ax.set_xlim(0, 100)
ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
ax.legend(ncol=3, frameon=False, loc="lower left", bbox_to_anchor=(0, -0.22))
ax.set_title("No empty cells, but up to 35% of a field is a 'check with the organization' placeholder",
             loc="left", fontsize=12)
fig.savefig(OUT / "fig_b_criteria_status.png")
plt.close(fig)

# C. aid-type summary ------------------------------------------------------------------
g = df.groupby("aid_type_en")
aid = pd.DataFrame({
    "programs": g.size(),
    "share %": g.size() / N * 100,
    "no GPA req. %": g["gpa_criteria_status"].apply(lambda s: (s == "none").mean() * 100),
    "no income req. %": g["income_criteria_status"].apply(lambda s: (s == "none").mean() * 100),
    "region-tied %": g["region_status"].apply(lambda s: (s == "r").mean() * 100),
    "median amount (10k KRW)": g["amount_manwon"].median(),
}).sort_values("programs", ascending=False).round(1)
aid.to_csv(OUT / "table_aid_type.csv")

# D. region: what the same student finds in each province --------------------------------
provinces = ["Seoul", "Busan", "Daegu", "Incheon", "Gwangju", "Daejeon", "Ulsan", "Sejong",
             "Gyeonggi", "Gangwon", "Chungbuk", "Chungnam", "Jeonbuk", "Jeonnam", "Gyeongbuk",
             "Gyeongnam", "Jeju"]
by_prov = pd.DataFrame([{"province": p, **{k: v for k, v in
                         match("4년제(5~6년제포함)", "대학3학기", "공학계열", p).items() if k != "_rows"}}
                        for p in provinces]).sort_values("matches")
by_prov.to_csv(OUT / "table_matches_by_province.csv", index=False)
nationwide = int((by_prov["matches"] - by_prov["own province only"]).iloc[0])

fig, ax = plt.subplots(figsize=(8, 5))
ax.barh(by_prov["province"], [nationwide] * len(by_prov), color=LIGHT, label="Nationwide programs")
ax.barh(by_prov["province"], by_prov["own province only"], left=nationwide, color=NAVY,
        label="Programs only for that province")
for y, (m, own) in enumerate(zip(by_prov["matches"], by_prov["own province only"])):
    ax.text(m + 4, y, f"{m}", va="center", fontsize=9)
ax.set_xlabel("Matching programs")
ax.legend(frameon=False, ncol=2, loc="upper left", bbox_to_anchor=(0, -0.1))
lo, hi = by_prov.iloc[0], by_prov.iloc[-1]
ax.set_title(f"Same student, different province: {lo['matches']} ({lo['province']}) "
             f"to {hi['matches']} ({hi['province']}) programs", loc="left", fontsize=12)
fig.text(0, -0.08, "Profile: 4-year university, 3rd semester, engineering. Data: KOSAF file 2026-11-10.",
         fontsize=8, color="#555")
fig.savefig(OUT / "fig_d_matches_by_province.png")
plt.close(fig)

# E. funnel for the main example student -------------------------------------------------
ex = match("4년제(5~6년제포함)", "대학3학기", "공학계열", "Jeonnam")
funnel = pd.DataFrame({"stage": ["All programs", "School type, semester, major", "Region (Jeonnam)",
                                 "Open or upcoming on 10 Nov"],
                       "programs": [N, ex["after school/semester/major"], ex["matches"],
                                    ex["open on 10 Nov"] + ex["upcoming"]]})
funnel.to_csv(OUT / "table_funnel_jeonnam.csv", index=False)
fig, ax = plt.subplots(figsize=(8, 2.8))
ax.barh(funnel["stage"], funnel["programs"], color=[LIGHT, GREY, NAVY, GOLD])
for y, v in enumerate(funnel["programs"]):
    ax.text(v + 15, y, f"{v:,}", va="center", fontsize=10)
ax.invert_yaxis()
ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
ax.set_title(f"From {N:,} programs to {funnel['programs'].iloc[-1]} a Jeonnam engineering "
             "student can apply for now", loc="left", fontsize=12)
fig.savefig(OUT / "fig_e_funnel.png")
plt.close(fig)

# F. the three example students (Table 2 of the report) ------------------------------------
profiles = [("4-year, 3rd sem., engineering, Jeonnam", "4년제(5~6년제포함)", "대학3학기", "공학계열", "Jeonnam"),
            ("College freshman, humanities, Seoul", "전문대(2~3년제)", "대학신입생", "인문계열", "Seoul"),
            ("Master's 2nd+ sem., natural sciences, Busan", "일반대학원", "석사2학기이상", "자연계열", "Busan")]
students = pd.DataFrame([{"student": name, **{k: v for k, v in match(*args).items() if k != "_rows"}}
                         for name, *args in profiles])
students.to_csv(OUT / "table_example_students.csv", index=False)

# G. amounts and links ---------------------------------------------------------------------
amt = df["amount_manwon"]
amounts = pd.DataFrame({"measure": ["amount found %", "median (10k KRW)", "25th percentile",
                                    "75th percentile", "max"],
                        "value": [round(amt.notna().mean() * 100, 1), amt.median(),
                                  amt.quantile(.25), amt.quantile(.75), amt.max()]})
amounts.to_csv(OUT / "table_amounts.csv", index=False)

if __name__ == "__main__":
    pd.set_option("display.width", 160)
    print(timing.to_string(index=False), "\n")
    print(crit.round(1), "\n")
    print(aid, "\n")
    print(by_prov.to_string(index=False), "\n")
    print(funnel.to_string(index=False), "\n")
    print(students.to_string(index=False), "\n")
    print(amounts.to_string(index=False))
    print("\nwritten to", OUT.relative_to(ROOT))
