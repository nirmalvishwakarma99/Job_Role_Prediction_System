import io
import json
import re
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from pypdf import PdfReader

SKILL_BANK = [
    "python", "sql", "machine learning", "deep learning", "nlp", "data analysis",
    "data visualization", "statistics", "feature engineering", "eda",
    "pandas", "numpy", "scikit-learn", "tensorflow", "pytorch", "xgboost", "catboost",
    "spacy", "matplotlib", "seaborn", "power bi", "tableau", "excel",
    "aws", "azure", "gcp", "docker", "kubernetes", "mlops", "git", "linux",
    "java", "javascript", "typescript", "react", "node.js", "fastapi", "flask", "django",
    "spark", "airflow", "etl", "rest api", "microservices", "ci/cd", "agile",
    "playwright", "selenium", "beautifulsoup", "scrapy", "llms", "transformers", "hugging face"
]

SKILL_SYNONYMS = {
    "statistical analysis": "statistics",
    "microsoft excel": "excel",
    "data analysis & visualization": "data visualization",
    "matplotlib": "data visualization",
    "seaborn": "data visualization",
    "exploratory data analysis": "eda",
    "github": "git",
}

MONTH_MAP = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

NOISE_SKILLS = {
    "cloud9", "dreamweaver", "flash", "vb6", "cobol", "perl", "frontpage",
}


def _extract_docx_without_lxml(raw_bytes: bytes) -> str:
    """Fallback .docx reader using built-in zipfile + ElementTree."""
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        xml_content = zf.read("word/document.xml")
    root = ET.fromstring(xml_content)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    paragraphs = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        if texts:
            paragraphs.append("".join(texts))
    return "\n".join(paragraphs)


def extract_resume_text(file_input) -> str:
    if isinstance(file_input, (str, Path)):
        path = Path(file_input)
        ext = path.suffix.lower()
        raw = path.read_bytes()
    else:
        ext = Path(file_input.name).suffix.lower()
        raw = file_input.getvalue()

    if ext == ".txt":
        return raw.decode("utf-8", errors="ignore")
    if ext == ".docx":
        try:
            import docx  # type: ignore
            doc = docx.Document(io.BytesIO(raw))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception:
            return _extract_docx_without_lxml(raw)
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join((page.extract_text() or "") for page in reader.pages)

    raise ValueError(f"Unsupported file format: {ext}")


def _estimate_experience_years(text: str) -> float:
    lower = text.lower()
    now = datetime.now()
    total_months = 0

    exp_section = lower
    if "experience" in lower:
        exp_section = lower.split("experience", 1)[1]
        for stop_hdr in ["projects", "education", "certifications"]:
            if stop_hdr in exp_section:
                exp_section = exp_section.split(stop_hdr, 1)[0]

    date_range_pattern = re.compile(
        r"\b([a-z]{3,9})\s+(20\d{2})\s*[-–to]+\s*(?:([a-z]{3,9})\s+(20\d{2})|(present|current|till date))\b"
    )
    for m_start, y_start, m_end, y_end, present_flag in date_range_pattern.findall(exp_section):
        if m_start in MONTH_MAP:
            start_idx = int(y_start) * 12 + MONTH_MAP[m_start]
            if present_flag:
                end_idx = now.year * 12 + now.month
            elif m_end in MONTH_MAP:
                end_idx = int(y_end) * 12 + MONTH_MAP[m_end]
            else:
                continue
            if end_idx >= start_idx:
                total_months += (end_idx - start_idx) + 1

    years_from_dates = round(total_months / 12.0, 1)

    explicit_years = max(
        [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", exp_section)],
        default=0.0,
    )
    explicit_months = sum(
        float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:months?|mos?)", exp_section)
    )
    years_from_explicit = max(explicit_years, round(explicit_months / 12.0, 1))

    return max(years_from_dates, years_from_explicit)


def parse_resume_details(file_input) -> dict:
    text = extract_resume_text(file_input)
    lower = text.lower()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    candidate_name = lines[0] if lines else "Unknown"
    emails = re.findall(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", text)
    phones = re.findall(r"(?:\+?\d{1,3}[\s\)-]*)?\d{10}", text)
    linkedin = re.findall(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[a-zA-Z0-9_-]+", text, re.I)
    github = re.findall(r"(?:https?://)?(?:www\.)?github\.com/[a-zA-Z0-9_-]+", text, re.I)
    loc_match = re.search(r"Location:\s*([^|\n]+)", text, re.I)

    edu_lines = [
        ln for ln in lines
        if any(
            k in ln.lower()
            for k in [
                "b.tech", "b.e", "b.sc", "m.tech", "m.sc",
                "mca", "bca", "bachelor", "master", "university", "cgpa"
            ]
        )
    ]

    exp_years = _estimate_experience_years(text)

    if exp_years < 1.5:
        exp_level = "Entry"
    elif exp_years < 4.0:
        exp_level = "Mid"
    elif exp_years < 8.0:
        exp_level = "Senior"
    else:
        exp_level = "Lead"

    detected_skills = set()
    for sk in SKILL_BANK:
        if re.search(r"(?<!\w)" + re.escape(sk) + r"(?!\w)", lower):
            detected_skills.add(sk)
    for variant, canonical in SKILL_SYNONYMS.items():
        if re.search(r"(?<!\w)" + re.escape(variant) + r"(?!\w)", lower):
            detected_skills.add(canonical)

    skills = sorted(detected_skills)

    sections = {
        sec: bool(re.search(rf"\b{sec}\b", lower))
        for sec in ["experience", "education", "skills", "projects", "certifications"]
    }

    return {
        "name": candidate_name,
        "email": emails[0] if emails else None,
        "phone": phones[0] if phones else None,
        "location": loc_match.group(1).strip() if loc_match else None,
        "linkedin": linkedin[0] if linkedin else None,
        "github": github[0] if github else None,
        "education": edu_lines[:2],
        "experience_years": exp_years,
        "experience_level": exp_level,
        "skills": skills,
        "skills_text": " ".join(skills),
        "sections": sections,
        "word_count": len(text.split()),
        "raw_text": text,
    }


import os


def _call_ollama(prompt: str, model: str | None = None, timeout: int = 30) -> str:
    provider = os.getenv("LLM_PROVIDER", "ollama").lower()
    model_name = model or os.getenv("LLM_MODEL", "llama3.2:3b")

    if provider == "openai_compat":
        base_url = os.getenv("LLM_BASE_URL", "").rstrip("/")
        api_key = os.getenv("LLM_API_KEY", "")
        if not base_url or not api_key:
            return ""
        url = f"{base_url}/chat/completions"
        payload = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.25,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }
    else:
        base_url = os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")
        url = f"{base_url}/api/generate"
        payload = {
            "model": model_name,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.25},
        }
        headers = {"Content-Type": "application/json"}

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if provider == "openai_compat":
                choices = data.get("choices") or []
                return (choices[0]["message"]["content"] if choices else "").strip()
            return (data.get("response") or "").strip()
    except Exception as exc:
        print(f"[LLM warning] {exc}")
        return ""


# def _call_ollama(prompt: str, model: str = "llama3.2:3b", timeout: int = 90) -> str:
#     url = "http://localhost:11434/api/generate"
#     payload = {
#         "model": model,
#         "prompt": prompt,
#         "stream": False,
#         "options": {"temperature": 0.25},
#     }
#     req = urllib.request.Request(
#         url,
#         data=json.dumps(payload).encode("utf-8"),
#         headers={"Content-Type": "application/json"},
#         method="POST",
#     )
#     try:
#         with urllib.request.urlopen(req, timeout=timeout) as resp:
#             data = json.loads(resp.read().decode("utf-8"))
#             return (data.get("response") or "").strip()
#     except Exception as exc:
#         print(f"[Ollama warning] {exc}")
#         return ""


def _parse_json_list(raw: str) -> list[str]:
    if not raw:
        return []
    cleaned = raw.strip()
    match = re.search(r"\[[\s\S]*\]", cleaned)
    candidate = match.group(0) if match else cleaned
    try:
        parsed = json.loads(candidate)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except Exception:
        pass
    lines = [
        ln.lstrip("-*•0123456789. ").strip().strip('"').strip(",")
        for ln in cleaned.splitlines()
    ]
    return [ln for ln in lines if ln and ln not in ("[", "]")]


# --- AI-Driven Skill Roadmap Generation (No Hardcoded Role-Skill Dictionary) ---

def experience_band(exp_years: float) -> str:
    if exp_years < 0.8:
        return "Fresher (0–1 yr)"
    if exp_years <= 2.2:
        return "Junior (1–2 yrs)"
    if exp_years <= 5.0:
        return "Mid (2–5 yrs)"
    return "Senior (5+ yrs)"


def _clean_skill_items(items: list[str], limit: int = 12) -> list[str]:
    seen = set()
    cleaned = []
    for raw in items:
        sk = str(raw).strip().lower()
        sk = SKILL_SYNONYMS.get(sk, sk)
        if not sk or sk in NOISE_SKILLS or len(sk) > 45 or sk in seen:
            continue
        seen.add(sk)
        cleaned.append(sk)
        if len(cleaned) >= limit:
            break
    return cleaned


def _ai_fallback_roadmap(designation: str, dataset_skills: list[str], band: str) -> dict:
    """Lightweight non-hardcoded fallback when Ollama is offline/unavailable."""
    ds_clean = _clean_skill_items(dataset_skills, limit=20)
    mid = max(5, len(ds_clean) // 2)
    basic = ds_clean[:mid]
    inter = ds_clean[mid:]
    inter_cap = 8 if band.startswith("Fresher") else 12
    return {
        "stage_band": band,
        "source": "dataset-fallback",
        "basic": basic[:12],
        "intermediate": inter[:inter_cap],
    }


def generate_role_roadmap(
    designation: str,
    exp_years: float,
    dataset_skills: list[str] | None = None,
    use_llm: bool = True,
    model: str = "llama3.2:3b",
) -> dict:
    """Generates a realistic Basic -> Intermediate skill roadmap using Ollama."""
    band = experience_band(exp_years)
    ds_list = dataset_skills or []
    fallback = _ai_fallback_roadmap(designation, ds_list, band)

    if not use_llm:
        return fallback

    context_hint = (
        f"Reference dataset skills for context (expand beyond these to match real market demand): "
        f"{', '.join(_clean_skill_items(ds_list, limit=10))}."
        if ds_list
        else ""
    )

    prompt = (
        f"You are a senior hiring manager in today's competitive tech & analytics job market.\n"
        f"Role: '{designation}' | Candidate stage: '{band}'.\n"
        f"{context_hint}\n"
        "Basic/entry-only buzzwords are NOT enough to get hired today. "
        "Generate a practical, realistic skill roadmap with two JSON keys: \"basic\" and \"intermediate\".\n"
        "- \"basic\" (10-12 skills): solid working fundamentals needed to pass screening & build real projects "
        "(e.g., practical SQL, data cleaning/wrangling, core programming, statistics/metrics, git, testing/debugging).\n"
        "- \"intermediate\" (8-12 skills): job-ready applied skills expected to actually land offers for '{designation}' "
        "in today's market (e.g., feature engineering, model tuning/evaluation, APIs/deployment, BI/cloud workflows, "
        "data modeling, automation, or modern AI/LLM tooling relevant to the role).\n"
        "Rules: return ONLY valid JSON {\"basic\": [...], \"intermediate\": [...]}; "
        "lowercase concise skill names; no legacy/dead tools."
    )
    raw = _call_ollama(prompt, model=model)
    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return fallback

    try:
        obj = json.loads(match.group(0))
        basic = _clean_skill_items(obj.get("basic", []), limit=12)
        inter_raw = _clean_skill_items(obj.get("intermediate", []), limit=16)
        inter = [s for s in inter_raw if s not in set(basic)]
        inter_cap = 8 if band.startswith("Fresher") else 12
        if len(basic) >= 5 and len(inter) >= 4:
            return {
                "stage_band": band,
                "source": f"ollama:{model}",
                "basic": basic,
                "intermediate": inter[:inter_cap],
            }
    except Exception:
        pass
    return fallback


def generate_roles_from_skills(
    skills: list[str],
    exp_years: float,
    model: str = "llama3.2:3b",
) -> list[str]:
    """Suggests relevant job designations from extracted skills and experience years."""
    if not skills:
        return []
    prompt = (
        f"Given skills [{', '.join(skills)}] and {exp_years} years of experience, "
        "suggest 5 realistic job designations for today's job market. "
        'Respond ONLY with a JSON array of strings, e.g. ["Data Scientist", "Data Analyst"].'
    )
    raw = _call_ollama(prompt, model=model)
    return _parse_json_list(raw)[:5]