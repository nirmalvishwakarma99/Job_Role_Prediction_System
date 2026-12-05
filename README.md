# Job Role Prediction, ATS Analyzer & Career Roadmap System

An end-to-end resume intelligence app built with Python and Streamlit. It parses PDF, DOCX, and TXT resumes, scores ATS readiness, ranks the top 5 job roles against structured role profiles, estimates experience-adjusted compensation in LPA, and builds Basic → Intermediate skill roadmaps for fresher and junior candidates.

## Why This Architecture

Most student resume projects either dump regex matches or let an LLM hallucinate a match score. This project separates deterministic scoring from roadmap generation:

- **Dataset-grounded ranking** computes role fit and missing skills repeatably from `models/role_profiles.json` (built from ~10,000 role rows).
- **LLM enrichment** structures Basic → Intermediate study paths rather than deciding who ranks #1.
- **Graceful fallback** splits dataset skills into two stages if local Ollama or a hosted API times out or returns malformed JSON.

## Tech Stack

| Layer | Technology | Role in the Project |
| --- | --- | --- |
| UI & Caching | `streamlit` | Responsive 4-tab layout, top metric strip, `@st.cache_data` keyed on SHA-256 file bytes |
| Document Parsing | `pypdf`, `python-docx` (optional), `zipfile` + `xml.etree.ElementTree` | Reads PDF, DOCX, and TXT; XML fallback avoids `lxml` issues on Windows |
| Extraction Logic | `re`, `datetime` | Extracts contact links, section flags, synonym-normalized skills, and date-range tenure |
| Scoring & Math | `numpy`, `scikit-learn` | Weighted skill/experience matching, clamped salary multipliers, evaluation metrics |
| LLM Integration | `urllib.request`, Ollama (`llama3.2:3b`), OpenAI-compatible REST | Local `/api/generate` by default; switches to `/chat/completions` in cloud deployments |
| Deployment | GitHub + Streamlit Community Cloud | Secrets via `st.secrets` → `os.environ` with local no-secrets guard |

## How the Pipeline Works

1. **Text & detail extraction (`src/features/feature_extraction.py`)**
   - `extract_resume_text()` handles `.pdf`, `.docx`, and `.txt`. For `.docx`, it tries `python-docx` and falls back to reading `word/document.xml`.
   - `_estimate_experience_years()` parses date ranges (`Mon YYYY – Mon YYYY` / `Present`) and explicit year/month mentions inside the experience block, taking the higher value.
   - `parse_resume_details()` maps skills through `SKILL_BANK` + `SKILL_SYNONYMS` and assigns `Entry` (`<1.5` yrs), `Mid` (`<4.0`), `Senior` (`<8.0`), or `Lead` (`8.0+`).
2. **Role ranking & ATS scoring (`src/matching/skill_matching.py`, `src/evaluation/evaluate_model.py`)**
   - Weighted skill coverage carries **75%** of role match; proximity to each role's `avg_exp_years` carries **25%**.
   - `score_resume_ats()` evaluates the parsed resume against the #1 role's top skills and builds Pros/Cons feedback.
3. **Level-aware salary estimate (`src/matching/skill_matching.py`)**
   - Uses `salary_by_level` from `models/role_profiles.json` when available.
   - Otherwise scales `avg_salary_lpa` with a level multiplier (`Entry: 0.55`, `Mid: 0.90`, `Senior: 1.25`, `Lead: 1.55`) and a clamped experience ratio (`0.50`–`1.35`), using `0.5` yrs as the floor for freshers. Figures are dataset-derived estimates, not city- or company-adjusted offers.
4. **Experience-scoped roadmaps (`generate_role_roadmap`)**
   - Maps tenure into `Fresher (0–1 yr)`, `Junior (1–2 yrs)`, `Mid (2–5 yrs)`, or `Senior (5+ yrs)`, capping intermediate items tighter for freshers (`8` vs `12`).
   - Runs LLM enrichment on the top 2 roles (`idx < 2`) to keep CPU latency reasonable, strips stale tools (`NOISE_SKILLS`), and tags each skill as `have` vs `missing`.
   - Surfaces the #1 role's missing Basic and Intermediate items as a prioritized Skill Bridge plan.

## Project Structure

```text
Job-Role-Prediction-System/
├── app/
│   └── app.py                      # Streamlit UI, secrets sync, SHA-256 caching
├── models/
│   └── role_profiles.json          # Aggregated skill weights, avg exp, salary stats
├── src/
│   ├── evaluation/
│   │   └── evaluate_model.py       # ATS scoring + model evaluation helpers
│   ├── features/
│   │   └── feature_extraction.py   # Resume parser + Ollama / OpenAI-compat roadmap builder
│   └── matching/
│       └── skill_matching.py       # Top-5 ranking, salary band, skill bridge assembly
├── requirements.txt
└── README.md
```

## Run Locally

```bash
git clone [https://github.com/nirmalvishwakarma99/Job__Role_Prediction_System.git
cd Job__Role_Prediction_System
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Optional local LLM setup (Ollama listens on `http://localhost:11434` by default):

```bash
ollama pull llama3.2:3b
ollama serve
```

Start the app:

```bash
python -m streamlit run app/app.py
```
