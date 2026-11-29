import fs from "fs";

const mainPath = "backend/app/main.py";
let src = fs.readFileSync(mainPath, "utf8");

if (!src.includes("validate_and_repair_roadmap")) {
  const importBlock = `try:
    from .roadmap_validator import validate_and_repair_roadmap
except ImportError:
    from roadmap_validator import validate_and_repair_roadmap
`;

  src = src.replace(
    "from pydantic import BaseModel, Field\n",
    "from pydantic import BaseModel, Field\n\n" + importBlock
  );
}

const helperFunc = `
def _run_roadmap_validation_engine(
    roadmap_obj: Dict[str, Any],
    skill_profile: Dict[str, Any],
    target_role: str,
    daily_hours: float,
) -> Dict[str, Any]:
    raw_phases = roadmap_obj.get("phases") if isinstance(roadmap_obj, dict) else []
    cap_minutes = int(round(min(max(float(daily_hours or 2.0) * 60, 15), 120)))

    raw_weeks = []
    if isinstance(raw_phases, list):
        for idx, ph in enumerate(raw_phases, start=1):
            if not isinstance(ph, dict):
                continue
            mins = int(round(min(max(float(ph.get("daily_hours", daily_hours or 2.0)) * 60, 15), 120)))
            focus_text = str(ph.get("learning_focus") or ph.get("skill") or f"Week {idx} Module").strip()
            skill_label = str(ph.get("skill") or "").strip()
            topics = [t for t in [skill_label, focus_text] if t]
            practical = str(ph.get("hands_on_deliverable") or "").strip()
            raw_weeks.append({
                "week": idx,
                "focus": focus_text,
                "topics": topics,
                "daily_minutes": mins,
                "practical_task": practical,
                "deliverable": practical or f"Week {idx} Deliverable",
            })

    flat_skills: Dict[str, Any] = {}
    if isinstance(skill_profile, dict):
        core_lvls = skill_profile.get("core_levels")
        if isinstance(core_lvls, dict):
            for k, v in core_lvls.items():
                flat_skills[str(k)] = v
        for k, v in skill_profile.items():
            if k != "core_levels":
                flat_skills[str(k)] = v

    res = validate_and_repair_roadmap(
        raw_weeks=raw_weeks,
        user_skills=flat_skills,
        target_role=target_role,
        daily_cap_minutes=cap_minutes,
    )

    validation_dict = {
        "is_valid": res.is_valid,
        "repaired": res.repaired,
        "errors": res.errors,
        "warnings": res.warnings,
        "validated_weeks_count": len(res.weeks),
        "validated_weeks": res.weeks,
    }
    if isinstance(roadmap_obj, dict):
        roadmap_obj["validation"] = validation_dict
    return validation_dict
`;

if (!src.includes("_run_roadmap_validation_engine")) {
  src = src.replace(
    "# ---------------------------------------------------------------------------\n# Database Persistence Helpers",
    helperFunc + "\n# ---------------------------------------------------------------------------\n# Database Persistence Helpers"
  );
}

src = src.replace(
  '        return {"roadmap": base_plan, "source": "structured_engine_no_api_key"}',
  '        _run_roadmap_validation_engine(base_plan, skill_profile, target_role, safe_hours)\n        return {"roadmap": base_plan, "source": "structured_engine_no_api_key", "validation": base_plan.get("validation")}'
);

src = src.replace(
  '        return {"roadmap": merged, "source": "gemini-2.5-flash"}',
  '        _run_roadmap_validation_engine(merged, skill_profile, target_role, safe_hours)\n        return {"roadmap": merged, "source": "gemini-2.5-flash", "validation": merged.get("validation")}'
);

src = src.replace(
  '        "roadmap": gen_result["roadmap"],\n        "source": gen_result["source"],\n    }',
  '        "roadmap": gen_result["roadmap"],\n        "validation": gen_result.get("validation") or gen_result["roadmap"].get("validation"),\n        "source": gen_result["source"],\n    }'
);

fs.writeFileSync(mainPath, src, "utf8");
console.log("PATCHED_BACKEND_MAIN_PY");
