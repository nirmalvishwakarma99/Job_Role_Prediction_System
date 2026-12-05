import json
from pathlib import Path
import numpy as np
from src.data.preprocessing import PROCESSED_CSV, preprocess_jobs

BASE_DIR = Path(__file__).resolve().parents[2]
MODELS_DIR = BASE_DIR / "models"


def train_and_save():
    rows = preprocess_jobs(output_path=PROCESSED_CSV)

    role_groups: dict[str, list[dict]] = {}
    for r in rows:
        role_groups.setdefault(r["Job_Designation"], []).append(r)

    profiles = {}
    for role, grp in role_groups.items():
        skill_counts: dict[str, int] = {}
        for item in grp:
            for sk in item["skills_list"]:
                skill_counts[sk] = skill_counts.get(sk, 0) + 1

        total_rows = max(len(grp), 1)
        ranked_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)
        top_skills = [sk for sk, _ in ranked_skills[:15]]
        skill_weights = {
            sk: round(cnt / total_rows, 4) for sk, cnt in ranked_skills[:25]
        }

        exp_arr = np.array([x["Experience_Years"] for x in grp], dtype=float)
        avg_sal_arr = np.array([x["Avg_Salary_LPA"] for x in grp], dtype=float)
        min_sal_arr = np.array([x["Min_Salary_LPA"] for x in grp], dtype=float)
        max_sal_arr = np.array([x["Max_Salary_LPA"] for x in grp], dtype=float)

        profiles[role] = {
            "sample_count": len(grp),
            "top_skills": top_skills,
            "skill_weights": skill_weights,
            "avg_exp_years": round(float(np.mean(exp_arr)), 2) if len(exp_arr) else 0.0,
            "avg_salary_lpa": round(float(np.mean(avg_sal_arr)), 2) if len(avg_sal_arr) else 0.0,
            "min_salary_lpa": round(float(np.mean(min_sal_arr)), 2) if len(min_sal_arr) else 0.0,
            "max_salary_lpa": round(float(np.mean(max_sal_arr)), 2) if len(max_sal_arr) else 0.0,
        }

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    with open(MODELS_DIR / "role_profiles.json", "w", encoding="utf-8") as f:
        json.dump(profiles, f, indent=2)

    print(f"Processed {len(rows)} rows across {len(profiles)} job roles.")
    return profiles


if __name__ == "__main__":
    train_and_save()