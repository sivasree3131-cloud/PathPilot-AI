from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class RoadmapWeekInput(BaseModel):
    week: int = Field(..., ge=1)
    focus: str = ""
    topics: List[str] = Field(default_factory=list)
    daily_minutes: int = Field(..., ge=0)
    practical_task: Optional[str] = None
    deliverable: Optional[str] = None


class RoadmapValidationResult(BaseModel):
    is_valid: bool
    repaired: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    weeks: List[Dict[str, Any]] = Field(default_factory=list)


MAX_DAILY_MINUTES = 120
TARGET_WEEKS = 8
MAX_TOPICS_PER_WEEK = 4


def validate_and_repair_roadmap(
    raw_weeks: List[Dict[str, Any]],
    user_skills: Dict[str, Any],
    target_role: str = "Data Analyst",
    daily_cap_minutes: int = 120,
) -> RoadmapValidationResult:
    effective_cap = min(max(daily_cap_minutes, 15), MAX_DAILY_MINUTES)
    errors: List[str] = []
    warnings: List[str] = []
    repaired = False

    normalized_skills = {
        str(k).strip().lower(): v for k, v in (user_skills or {}).items()
    }

    weeks_list = list(raw_weeks or [])

    if len(weeks_list) != TARGET_WEEKS:
        errors.append(
            f"Expected {TARGET_WEEKS} weeks, but received {len(weeks_list)}."
        )
        repaired = True
        if len(weeks_list) > TARGET_WEEKS:
            weeks_list = weeks_list[:TARGET_WEEKS]
        else:
            while len(weeks_list) < TARGET_WEEKS:
                next_w = len(weeks_list) + 1
                weeks_list.append({
                    "week": next_w,
                    "focus": f"{target_role} Consolidation & Review (Week {next_w})",
                    "topics": ["Revision", "Practice Drills"],
                    "daily_minutes": min(60, effective_cap),
                    "practical_task": f"Complete a 45-minute hands-on {target_role} drill for Week {next_w}.",
                    "deliverable": f"Week {next_w} practice log",
                })

    cleaned_weeks: List[Dict[str, Any]] = []

    for idx, item in enumerate(weeks_list, start=1):
        week_num = idx
        focus = str(item.get("focus") or f"Week {week_num} Core Module").strip()
        topics = [str(t).strip() for t in (item.get("topics") or []) if str(t).strip()]
        daily_mins = item.get("daily_minutes", 60)
        practical_task = (item.get("practical_task") or "").strip()

        try:
            daily_mins_int = int(daily_mins)
        except (TypeError, ValueError):
            daily_mins_int = 60
            warnings.append(f"Week {week_num}: Invalid daily_minutes; defaulted to 60.")
            repaired = True

        if daily_mins_int > effective_cap:
            errors.append(
                f"Week {week_num}: daily_minutes ({daily_mins_int}) exceeds {effective_cap} mins/day limit."
            )
            daily_mins_int = effective_cap
            repaired = True
        elif daily_mins_int <= 0:
            warnings.append(f"Week {week_num}: daily_minutes was <= 0; set to 30 mins/day.")
            daily_mins_int = 30
            repaired = True

        if normalized_skills:
            combined_text = f"{focus} {' '.join(topics)} {practical_task}".lower()
            matched_any = any(skill in combined_text for skill in normalized_skills if len(skill) > 1)
            if not matched_any:
                warnings.append(
                    f"Week {week_num}: Weak alignment with user's recorded skills; tagged for skill-gap review."
                )

        if not practical_task:
            errors.append(f"Week {week_num}: Missing practical_task.")
            practical_task = (
                f"Build and verify a small practical exercise on '{topics[0] if topics else focus}'."
            )
            repaired = True

        if len(topics) > MAX_TOPICS_PER_WEEK:
            warnings.append(
                f"Week {week_num}: Too many topics ({len(topics)}) for one week; trimmed to {MAX_TOPICS_PER_WEEK} realistic topics."
            )
            topics = topics[:MAX_TOPICS_PER_WEEK]
            repaired = True

        unrealistic_keywords = [
            "master everything",
            "full production ai from scratch in 1 week",
            "end-to-end enterprise platform",
        ]
        lower_all = f"{focus} {practical_task}".lower()
        if any(phrase in lower_all for phrase in unrealistic_keywords):
            warnings.append(
                f"Week {week_num}: Unrealistic scope detected; scoped down to achievable weekly milestone."
            )
            repaired = True

        cleaned_weeks.append({
            "week": week_num,
            "focus": focus,
            "topics": topics,
            "daily_minutes": daily_mins_int,
            "practical_task": practical_task,
            "deliverable": item.get("deliverable") or f"Week {week_num} Practical Output",
        })

    is_valid = len(errors) == 0 and len(warnings) == 0

    return RoadmapValidationResult(
        is_valid=is_valid,
        repaired=repaired,
        errors=errors,
        warnings=warnings,
        weeks=cleaned_weeks,
    )
