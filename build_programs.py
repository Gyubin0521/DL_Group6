"""Build web/programs.json from the KOSAF scholarship CSV.

Steps (each one is a function below):
  1. load_raw         read the CP949 CSV and rename the 22 Korean columns
  2. split_tokens     split glued multi-value fields (school type, semester, major)
  3. criterion_status classify each criterion text as none / specified / not in data
  4. find_regions     tag the province(s) a program is limited to
  5. extract_amount   first "N만원" figure in the support text, in units of 10,000 KRW
  6. fix_url          repair malformed homepage links
  7. export_json      write one program per line for the website

Run from the repository root:
    python preprocess/build_programs.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SCHOLARSHIP_CSV = ROOT / "data" / "scholarship_20261110.csv"
LOOKUP_CSV = ROOT / "data" / "sigungu_to_sido.csv"
OUT_JSON = ROOT / "web" / "programs.json"

COLS = {
    "번호": "no", "운영기관명": "org_name", "상품명": "program_name", "운영기관구분": "org_type",
    "상품구분": "product_type", "학자금유형구분": "aid_type", "대학구분": "school_type",
    "학년구분": "grade_level", "학과구분": "major_field", "성적기준 상세내용": "gpa_criteria",
    "소득기준 상세내용": "income_criteria", "지원내역 상세내용": "support_detail",
    "특정자격 상세내용": "special_qualification", "지역거주여부 상세내용": "residency_criteria",
    "선발방법 상세내용": "selection_method", "선발인원 상세내용": "recipients",
    "자격제한 상세내용": "restrictions", "추천필요여부 상세내용": "recommendation",
    "제출서류 상세내용": "documents", "홈페이지 주소": "homepage",
    "모집시작일": "apply_start", "모집종료일": "apply_end",
}

# Every value that appears in the glued fields. Index order matters: the website
# refers to these values by position (e.g. school_type 9 = 제한없음, 10 = 해당없음).
VOCAB = {
    "school_type": ["4년제(5~6년제포함)", "전문대(2~3년제)", "일반대학원", "전문대학원", "특정대학",
                    "기술대학", "원격대학", "학점은행제 대학", "해외대학", "제한없음", "해당없음"],
    "grade_level": ["대학신입생", "대학2학기", "대학3학기", "대학4학기", "대학5학기", "대학6학기",
                    "대학7학기", "대학8학기이상", "석사신입생(1학기)", "석사2학기이상", "박사과정",
                    "연령제한", "제한없음", "해당없음"],
    "major_field": ["공학계열", "교육계열", "사회계열", "예체능계열", "의약계열", "인문계열",
                    "자연계열", "특정학과", "제한없음", "해당없음"],
}

AID_EN = {"지역연고": "Local residency", "해당없음": "Not classified", "기타": "Other",
          "성적우수": "Academic merit", "특기자": "Special talent", "소득구분": "Income-based",
          "장애인": "Disability"}

REGIONS = {"Seoul": r"서울", "Busan": r"부산", "Daegu": r"대구", "Incheon": r"인천",
           "Gwangju": r"광주", "Daejeon": r"대전", "Ulsan": r"울산", "Sejong": r"세종",
           "Gyeonggi": r"경기", "Gangwon": r"강원", "Chungbuk": r"충북|충청북도",
           "Chungnam": r"충남|충청남도", "Jeonbuk": r"전북|전라북도", "Jeonnam": r"전남|전라남도",
           "Gyeongbuk": r"경북|경상북도", "Gyeongnam": r"경남|경상남도", "Jeju": r"제주"}
SIDO_EN = {"서울특별시": "Seoul", "부산광역시": "Busan", "대구광역시": "Daegu", "인천광역시": "Incheon",
           "광주광역시": "Gwangju", "대전광역시": "Daejeon", "울산광역시": "Ulsan",
           "세종특별자치시": "Sejong", "경기도": "Gyeonggi", "강원도": "Gangwon", "충청북도": "Chungbuk",
           "충청남도": "Chungnam", "전라북도": "Jeonbuk", "전라남도": "Jeonnam", "경상북도": "Gyeongbuk",
           "경상남도": "Gyeongnam", "제주특별자치도": "Jeju"}

NOT_IN_DATA = {"기관확인필요", "자세한사항은첨부파일또는홈페이지참고", "홈페이지참고", "00명"}


# 1 ------------------------------------------------------------------------------
def load_raw(path: Path = SCHOLARSHIP_CSV) -> pd.DataFrame:
    return pd.read_csv(path, encoding="cp949").rename(columns=COLS)


# 2 ------------------------------------------------------------------------------
def split_tokens(text: str, vocab: list[str]) -> tuple[list[str], str]:
    """Find known values longest first and remove them; return (values, leftover text)."""
    found, rest = [], str(text)
    for v in sorted(vocab, key=len, reverse=True):
        if v in rest:
            found.append(v)
            rest = rest.replace(v, "")
    return found, rest.strip()


# 3 ------------------------------------------------------------------------------
def criterion_status(text: str) -> str:
    """'none' = no requirement, 'unknown' = not in the data, 'spec' = a real condition."""
    t = re.sub(r"[○※\s]", "", str(text))
    if t == "해당없음":
        return "none"
    if t in NOT_IN_DATA:
        return "unknown"
    return "spec"


# 4 ------------------------------------------------------------------------------
def load_district_lookup(path: Path = LOOKUP_CSV) -> dict[str, str]:
    lk = pd.read_csv(path, encoding="utf-8-sig")
    return dict(zip(lk["군구"], lk["시도"].map(SIDO_EN)))


def find_regions(text: str, district_to_province: dict[str, str]) -> set[str]:
    text = str(text)
    found = {name for name, pat in REGIONS.items() if re.search(pat, text)}
    # "경기도 광주" is a city in Gyeonggi, not Gwangju Metropolitan City
    if "Gwangju" in found and re.search(r"경기도?\s*광주", text) \
            and not re.search(r"광주광역시|전남광주", text):
        found.discard("Gwangju")
    found |= {prov for dist, prov in district_to_province.items() if dist in text}
    return found


# 5 ------------------------------------------------------------------------------
AMOUNT_RE = r"(\d[\d,]*)\s*만\s*원"


def extract_amount(series: pd.Series) -> pd.Series:
    return series.str.extract(AMOUNT_RE)[0].str.replace(",", "").astype(float)


# 6 ------------------------------------------------------------------------------
_EXT = r"(?:dongnae|yangpyeong|iksan|php|jsp|aspx|asp|html|htm|action|cmd|office|tdf|9is|do)"
_MANUAL_URLS = {
    "http://www.jeju.go.kr/index.jejusso=ok": "https://www.jeju.go.kr/",
    "https://www.btp.or.kr/kor/Main.do;jsessionid=95DDA1ACECDBC3C5F350D185AA403C17.home1":
        "https://www.btp.or.kr/kor/Main.do",
    "http://dhnh.nonghyup.com/user/indexMain.dositeld=dhnh":
        "http://dhnh.nonghyup.com/user/indexMain.do?siteId=dhnh",
    "http://nhhanam.nonghyup.com/user/indexMain.dosited=nhhanam":
        "http://nhhanam.nonghyup.com/user/indexMain.do?siteId=nhhanam",
    "https://www.kisa.or.kr/401/formpostSeq=3732#fnPostAttachDownload":
        "https://www.kisa.or.kr/401/form?postSeq=3732",
    "https://koreapork.or.kr/board/view1Ncode=notice&number=38157&keyfield=&keyword=&page=1":
        "https://koreapork.or.kr/board/view1?Ncode=notice&number=38157&keyfield=&keyword=&page=1",
    "https://www.dbfoundation.or.kr/news/notice/noticeDetailid=AN2026040909030001&page=1":
        "https://www.dbfoundation.or.kr/news/notice/noticeDetail?id=AN2026040909030001&page=1",
    "https://www.dbfoundation.or.kr/news/notice/noticeDetailid=AN2026051113230001&page=1":
        "https://www.dbfoundation.or.kr/news/notice/noticeDetail?id=AN2026051113230001&page=1",
}


def fix_url(u: str) -> str:
    """Return a working URL, or '' when the source has none."""
    u = str(u).strip()
    if u in _MANUAL_URLS:
        return _MANUAL_URLS[u]
    if not u or u == "해당없음":
        return ""
    u = re.sub(r"^\d+\.\s*", "", u)                        # "3. https://..."
    u = re.sub(r"^htps://", "https://", u)
    if re.match(r"^https?[:;/]", u):                       # http//, https:/, http;//
        u = re.sub(r"^(https?)[:;]?/{0,2}(?=[^/])", lambda m: m.group(1) + "://", u)
    u = re.sub(r"^(https?://)+(https?://)", r"\2", u)      # http://http://
    if not re.match(r"^https?://", u):
        u = "http://" + u
    u = re.sub(r"^(https?://)www/", r"\1www.", u)          # https://www/eumseong.go.kr
    u = re.sub(r"\.(go|or)\.k(?=$|/)", r".\1.kr", u)       # .go.k -> .go.kr
    scheme, host, rest = re.match(r"^(https?://)([^/?#]+)(.*)$", u).groups()
    if re.search(r"[^\x00-\x7f]", host):                   # Korean domain -> punycode
        host = host.encode("idna").decode("ascii")
    if "?" not in rest and "=" in rest:                    # the missing "?"
        r2 = re.sub(r"(\." + _EXT + r")(?=[A-Za-z_]\w*=)", r"\1?", rest, count=1)
        if r2 == rest:
            r2 = re.sub(r"/(?=[A-Za-z_]\w*=)", "/?", rest, count=1)
        rest = r2
    return scheme + host + (rest or "/")


# pipeline ------------------------------------------------------------------------
def process(df: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return the cleaned table that both the analysis and the website use."""
    df = load_raw() if df is None else df.copy()
    for col, vocab in VOCAB.items():
        parsed = df[col].apply(lambda t: split_tokens(t, vocab))
        df[col + "_set"] = parsed.str[0].apply(set)
        df[col + "_left"] = parsed.str[1]
    for col in ["gpa_criteria", "income_criteria", "residency_criteria",
                "selection_method", "recipients", "restrictions"]:
        df[col + "_status"] = df[col].map(criterion_status)

    d2p = load_district_lookup()
    df["regions"] = df["residency_criteria"].apply(lambda t: find_regions(t, d2p))
    needs_region = (df["residency_criteria_status"] != "none") | (df["aid_type"] == "지역연고")
    fallback = needs_region & (df["regions"].str.len() == 0)
    df.loc[fallback, "regions"] = df.loc[fallback, "org_name"].apply(lambda t: find_regions(t, d2p))
    # r = tied to province(s), n = nationwide, u = region unclear
    df["region_status"] = np.select([df["regions"].str.len() > 0, ~needs_region],
                                    ["r", "n"], default="u")

    df["amount_manwon"] = extract_amount(df["support_detail"])
    df["url"] = df["homepage"].map(fix_url)
    df["apply_start"] = pd.to_datetime(df["apply_start"])
    df["apply_end"] = pd.to_datetime(df["apply_end"])
    df["aid_type_en"] = df["aid_type"].map(AID_EN)
    return df


def _clean_text(t: str, n: int = 600) -> str:
    t = re.sub(r"\s+", " ", str(t)).strip()
    return t[:n] + ("…" if len(t) > n else "")


FIELDS = ["org", "prog", "orgType", "aid", "school", "grade", "major", "regions", "rs",
          "gpaS", "gpa", "incS", "inc", "sup", "amt", "res", "selS", "sel", "n", "spec",
          "rst", "url", "start", "end"]


def export_json(df: pd.DataFrame, path: Path = OUT_JSON) -> None:
    idx = {c: {v: i for i, v in enumerate(VOCAB[c])} for c in VOCAB}
    rows = []
    for _, r in df.iterrows():
        rows.append([
            r["org_name"].strip(), r["program_name"].strip(), r["org_type"], r["aid_type_en"],
            sorted(idx["school_type"][x] for x in r["school_type_set"]),
            sorted(idx["grade_level"][x] for x in r["grade_level_set"]),
            sorted(idx["major_field"][x] for x in r["major_field_set"]),
            sorted(r["regions"]), r["region_status"],
            r["gpa_criteria_status"], _clean_text(r["gpa_criteria"]),
            r["income_criteria_status"], _clean_text(r["income_criteria"]),
            _clean_text(r["support_detail"]),
            None if pd.isna(r["amount_manwon"]) else float(r["amount_manwon"]),
            _clean_text(r["residency_criteria"], 300),
            r["selection_method_status"], _clean_text(r["selection_method"], 400),
            _clean_text(r["recipients"], 60), _clean_text(r["special_qualification"], 400),
            _clean_text(r["restrictions"], 400), r["url"],
            r["apply_start"].strftime("%Y-%m-%d"), r["apply_end"].strftime("%Y-%m-%d"),
        ])
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("[\n" + json.dumps({"vocab": VOCAB, "fields": FIELDS}, ensure_ascii=False) + ",\n")
        f.write(",\n".join(json.dumps(x, ensure_ascii=False) for x in rows))
        f.write("\n]\n")


if __name__ == "__main__":
    data = process()
    export_json(data)
    left = {c: int((data[c + "_left"] != "").sum()) for c in VOCAB}
    print(f"{len(data)} programs -> {OUT_JSON.relative_to(ROOT)}")
    print("leftover text after splitting:", left)
    print("region status:", data["region_status"].value_counts().to_dict())
    print("links repaired:", int(((data["url"] != data["homepage"].str.strip())
                                  & (data["url"] != data["homepage"].str.strip() + "/")
                                  & (data["url"] != "")).sum()),
          "| no link:", int((data["url"] == "").sum()))
