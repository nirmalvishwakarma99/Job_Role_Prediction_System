from sklearn.metrics import accuracy_score, classification_report

def evaluate_role_classifier(model, X_test, y_test) -> dict:
    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)
    classes = model.classes_

    top5_hits = 0
    for row_probs, actual in zip(probs, y_test):
        top5_labels = [classes[i] for i in row_probs.argsort()[::-1][:5]]
        if actual in top5_labels:
            top5_hits += 1

    return {
        "top1_accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "top5_accuracy": round(float(top5_hits / len(y_test)), 4),
        "report": classification_report(y_test, preds, zero_division=0),
    }

def score_resume_ats(parsed_resume: dict, target_role_skills: list[str]) -> dict:
    res_skills = set(parsed_resume.get("skills", []))
    target_skills = {s.lower() for s in target_role_skills}
    sections = parsed_resume.get("sections", {})
    wc = parsed_resume.get("word_count", 0)

    matched = sorted(res_skills & target_skills)
    missing = sorted(target_skills - res_skills)

    skill_pts = min(len(matched) / max(len(target_skills), 1), 1.0) * 60.0
    core_secs = ["experience", "education", "skills", "projects"]
    sec_pts = (sum(1 for s in core_secs if sections.get(s)) / len(core_secs)) * 25.0
    hygiene_pts = (10.0 if 250 <= wc <= 1200 else 5.0 if wc > 0 else 0.0) + (5.0 if parsed_resume.get("email") else 0.0)

    ats_score = round(min(skill_pts + sec_pts + hygiene_pts, 100.0), 1)

    pros, cons = [], []
    if matched:
        pros.append(f"Matched {len(matched)} target skills: {', '.join(matched[:6])}.")
    else:
        cons.append("Few or no target technical skills found in resume.")

    if sum(1 for s in core_secs if sections.get(s)) >= 3:
        pros.append("Contains key resume sections (Experience, Education, Skills, Projects).")
    else:
        missing_sec = [s.title() for s in core_secs if not sections.get(s)]
        cons.append(f"Missing core sections: {', '.join(missing_sec)}.")

    if parsed_resume.get("experience_years", 0) > 0:
        pros.append(f"Mentions ~{parsed_resume['experience_years']} years of experience.")
    else:
        cons.append("Years of experience not clearly specified.")

    if not (250 <= wc <= 1200):
        cons.append(f"Resume word count ({wc}) is outside the recommended 250–1,200 words.")
    if missing:
        cons.append(f"Skills to add for top role: {', '.join(missing[:6])}.")

    return {
        "ats_score": ats_score,
        "matched_skills": matched,
        "missing_skills": missing,
        "pros": pros,
        "cons": cons,
    }