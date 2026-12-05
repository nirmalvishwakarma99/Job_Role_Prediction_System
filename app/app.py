import hashlib
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import streamlit as st
from src.matching.skill_matching import analyze_resume_against_jobs

from streamlit.errors import StreamlitSecretNotFoundError

for key in ("LLM_PROVIDER", "LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY", "OLLAMA_URL"):
    try:
        val = st.secrets.get(key)
    except StreamlitSecretNotFoundError:
        break
    if val is not None and key not in os.environ:
        os.environ[key] = str(val)

st.set_page_config(
    page_title="Job Role & ATS Predictor",
    layout="wide",
    initial_sidebar_state="collapsed",
)


class _BytesUpload:
    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = data

    def getvalue(self) -> bytes:
        return self._data


@st.cache_data(show_spinner="Analyzing resume and building roadmaps...")
def run_analysis(file_name: str, file_bytes: bytes, file_hash: str, use_llm: bool) -> dict:
    _ = file_hash
    return analyze_resume_against_jobs(_BytesUpload(file_name, file_bytes), use_llm=use_llm)


st.title("Job Role & ATS Predictor")
st.caption("Dataset-ranked role matching · Experience-scoped roadmaps · LPA estimate")

with st.sidebar:
    use_llm = st.toggle("AI Roadmap Enrichment", value=True, key="enable_ollama_llm")
    st.caption("Falls back to dataset skills if no local or hosted LLM responds.")

uploaded = st.file_uploader(
    "Upload Resume (PDF, DOCX, TXT)",
    type=["pdf", "docx", "txt"],
    key="main_resume_uploader",
)

if not uploaded:
    st.info("Upload a PDF, DOCX, or TXT resume to see role fit, salary band, and skill roadmaps.")
    st.stop()

raw_bytes = uploaded.getvalue()
digest = hashlib.sha256(raw_bytes).hexdigest()[:16]
result = run_analysis(uploaded.name, raw_bytes, digest, use_llm)

parsed = result["parsed_details"]
top_role = result["top_5_roles"][0] if result["top_5_roles"] else None
sal = result["salary_range_lpa"]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Top Match", top_role["Job_Designation"] if top_role else "—")
m2.metric("Match Score", f"{top_role['Match_Score_Pct']}%" if top_role else "—")
m3.metric("ATS Score", f"{result['ats']['ats_score']} / 100")
m4.metric("Est. Salary", f"{sal['min_lpa']}–{sal['max_lpa']} LPA")

tab_roles, tab_ats, tab_bridge, tab_profile = st.tabs(
    ["Roles & Roadmaps", "ATS Breakdown", "Skill Bridge", "Parsed Profile"]
)

with tab_roles:
    for rank, role_item in enumerate(result["top_5_roles"], start=1):
        score_pct = float(role_item["Match_Score_Pct"])
        missing_str = ", ".join(role_item["Missing_Skills"]) or "None"
        with st.container(border=True):
            c_left, c_right = st.columns([3, 1])
            with c_left:
                st.markdown(f"**#{rank} — {role_item['Job_Designation']}**")
                st.caption(f"Dataset gaps: {missing_str}")
            with c_right:
                st.metric("Fit", f"{score_pct}%")
            st.progress(min(max(score_pct / 100.0, 0.0), 1.0))

            rm = role_item.get("Roadmap")
            if rm:
                with st.expander(
                    f"Roadmap · {rm['stage_band']} · {rm['source']}",
                    expanded=(rank == 1),
                ):
                    c1, c2 = st.columns(2)
                    with c1:
                        st.markdown("**Stage 1: Basic**")
                        st.write("Have:", ", ".join(rm["basic_have"]) or "None yet")
                        st.write("Learn first:", ", ".join(rm["basic_missing"]) or "Covered")
                    with c2:
                        st.markdown("**Stage 2: Intermediate**")
                        st.write("Have:", ", ".join(rm["intermediate_have"]) or "None yet")
                        st.write("Build next:", ", ".join(rm["intermediate_missing"]) or "Covered")

with tab_ats:
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Pros**")
        for p in result["ats"]["pros"]:
            st.success(p)
    with col2:
        st.markdown("**Cons**")
        for c in result["ats"]["cons"]:
            st.warning(c)
    st.info(
        f"Salary band ({sal.get('experience_level', 'Entry')}): "
        f"**{sal['min_lpa']} – {sal['max_lpa']} LPA** (avg **{sal['avg_lpa']} LPA**)"
    )

with tab_bridge:
    bridge = result.get("skill_bridge_plan", {})
    st.caption(f"Target role: {bridge.get('top_role') or '—'}")
    b1, b2 = st.columns(2)
    with b1:
        st.markdown("**Learn First (Basic)**")
        st.write(", ".join(bridge.get("basic_to_learn") or []) or "All basic skills covered.")
    with b2:
        st.markdown("**Build Next (Intermediate)**")
        st.write(", ".join(bridge.get("intermediate_to_build") or []) or "All intermediate skills covered.")

with tab_profile:
    p1, p2 = st.columns(2)
    with p1:
        st.write("**Email:**", parsed.get("email") or "—")
        st.write("**Phone:**", parsed.get("phone") or "—")
        st.write("**Location:**", parsed.get("location") or "—")
    with p2:
        st.write("**Experience:**", f"{parsed.get('experience_years', 0)} yrs ({parsed.get('experience_level', '—')})")
        st.write("**Detected skills:**", len(parsed.get("skills") or []))
    st.write(", ".join(parsed.get("skills") or []) or "No skills matched.")