import json
from pathlib import Path
import numpy as np
from src.evaluation.evaluate_model import score_resume_ats
from src.features.feature_extraction import (
    generate_role_roadmap,
    parse_resume_details,
)

BASE_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = BASE_DIR / "models"

LEVEL_SALARY_MULTIPLIER = {
    "Entry": 0.55,
    "Mid": 0.90,
    "Senior": 1.25,
    "Lead": 1.55,
}


def analyze_resume_against_jobs(resume_file, top_k: int = 5, use_llm: bool = True) -> dict:
    parsed = parse_resume_details(resume_file)
    with open(MODELS_DIR / "role_profiles.json", "r", encoding="utf-8") as f:
        profiles = json.load(f)

    user_skills = set(parsed.get("skills", []))
    user_exp = float(parsed.get("experience_years", 0.0))
    user_level = parsed.get("experience_level", "Entry")

    scored_roles = []
    for role, prof in profiles.items():
        weights = prof.get("skill_weights", {})
        top_skills = prof.get("top_skills", [])[:8]

        total_w = sum(weights.values()) or 1.0
        matched_w = sum(w for sk, w in weights.items() if sk in user_skills)
        skill_score = matched_w / total_w

        role_exp = float(prof.get("avg_exp_years", 2.0))
        exp_diff = abs(user_exp - role_exp)
        exp_score = max(0.0, 1.0 - (exp_diff / 8.0))

        combined_score = (0.75 * skill_score) + (0.25 * exp_score)
        missing_for_role = [sk for sk in top_skills if sk not in user_skills]

        scored_roles.append({
            "Job_Designation": role,
            "Match_Score_Pct": round(float(combined_score * 100), 1),
            "Missing_Skills": missing_for_role,
            "_prof": prof,
        })

    scored_roles.sort(key=lambda x: x["Match_Score_Pct"], reverse=True)

    primary_entry = scored_roles[0] if scored_roles else None
    primary_prof = primary_entry["_prof"] if primary_entry else {}
    primary_skills = primary_prof.get("top_skills", [])[:10]

    ats = score_resume_ats(parsed, primary_skills)

    # Salary calculation grounded by experience level
    lvl_sal = primary_prof.get("salary_by_level", {}).get(user_level)
    if isinstance(lvl_sal, dict) and {"min_lpa", "avg_lpa", "max_lpa"} <= set(lvl_sal.keys()):
        min_lpa = round(float(lvl_sal["min_lpa"]), 2)
        est_avg_lpa = round(float(lvl_sal["avg_lpa"]), 2)
        max_lpa = round(float(lvl_sal["max_lpa"]), 2)
    else:
        base_avg = float(primary_prof.get("avg_salary_lpa", 6.0))
        base_exp = max(float(primary_prof.get("avg_exp_years", 2.0)), 1.0)
        effective_exp = max(user_exp, 0.5)
        exp_ratio = float(np.clip(effective_exp / base_exp, 0.50, 1.35))
        level_mult = LEVEL_SALARY_MULTIPLIER.get(user_level, 0.65)

        est_avg_lpa = round(base_avg * level_mult * exp_ratio, 2)
        min_lpa = round(max(1.5, est_avg_lpa * 0.82), 2)
        max_lpa = round(max(min_lpa + 0.8, est_avg_lpa * 1.18), 2)

    top_5_roles = []
    for idx, item in enumerate(scored_roles[:top_k]):
        role = item["Job_Designation"]
        role_ds_skills = item["_prof"].get("top_skills", [])
        roadmap = generate_role_roadmap(
            designation=role,
            exp_years=user_exp,
            dataset_skills=role_ds_skills,
            use_llm=(use_llm and idx < 2),
        )
        basic_have = [s for s in roadmap["basic"] if s in user_skills]
        basic_missing = [s for s in roadmap["basic"] if s not in user_skills]
        inter_have = [s for s in roadmap["intermediate"] if s in user_skills]
        inter_missing = [s for s in roadmap["intermediate"] if s not in user_skills]

        top_5_roles.append({
            "Job_Designation": role,
            "Match_Score_Pct": item["Match_Score_Pct"],
            "Missing_Skills": item["Missing_Skills"],
            "Roadmap": {
                "stage_band": roadmap["stage_band"],
                "source": roadmap["source"],
                "basic_have": basic_have,
                "basic_missing": basic_missing,
                "intermediate_have": inter_have,
                "intermediate_missing": inter_missing,
            },
        })

    top_roadmap = top_5_roles[0]["Roadmap"] if top_5_roles else {}

    return {
        "parsed_details": {
            "name": parsed.get("name"),
            "email": parsed.get("email"),
            "phone": parsed.get("phone"),
            "location": parsed.get("location"),
            "experience_years": parsed.get("experience_years"),
            "experience_level": parsed.get("experience_level"),
            "skills": parsed.get("skills"),
        },
        "ats": ats,
        "top_5_roles": top_5_roles,
        "salary_range_lpa": {
            "min_lpa": min_lpa,
            "avg_lpa": est_avg_lpa,
            "max_lpa": max_lpa,
            "experience_level": user_level,
        },
        "skill_bridge_plan": {
            "top_role": top_5_roles[0]["Job_Designation"] if top_5_roles else "",
            "basic_to_learn": top_roadmap.get("basic_missing", []),
            "intermediate_to_build": top_roadmap.get("intermediate_missing", []),
        },
    }