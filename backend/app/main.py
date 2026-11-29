import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

try:
    from .roadmap_validator import validate_and_repair_roadmap
except ImportError:
    from roadmap_validator import validate_and_repair_roadmap

app = FastAPI(title="PathPilot AI Backend", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "pathpilot.db"


# ---------------------------------------------------------------------------
# Database Helpers & Schema Migration
# ---------------------------------------------------------------------------
def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_user_id_columns(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    for tbl in ("assessments", "roadmaps"):
        try:
            cols = [row[1] for row in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
            if cols and "user_id" not in cols:
                cur.execute(
                    f"ALTER TABLE {tbl} ADD COLUMN user_id TEXT NOT NULL DEFAULT 'default_user'"
                )
        except Exception:
            pass
    conn.commit()


def init_db() -> None:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                education TEXT NOT NULL DEFAULT '',
                interests TEXT NOT NULL DEFAULT '',
                skills TEXT NOT NULL DEFAULT '',
                target_role TEXT NOT NULL DEFAULT 'Data Analyst',
                daily_hours REAL NOT NULL DEFAULT 2.0,
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS assessments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER,
                user_id TEXT NOT NULL DEFAULT 'default_user',
                score REAL NOT NULL DEFAULT 0.0,
                level TEXT NOT NULL DEFAULT 'Beginner',
                answers_json TEXT NOT NULL DEFAULT '{}',
                skills_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS roadmaps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                assessment_id INTEGER,
                user_id TEXT NOT NULL DEFAULT 'default_user',
                daily_hours_per_day REAL NOT NULL DEFAULT 2.0,
                priority_order_json TEXT NOT NULL DEFAULT '[]',
                roadmap_json TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT 'deterministic_engine',
                created_at TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS milestones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                profile_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        _ensure_user_id_columns(conn)
        conn.commit()
    finally:
        conn.close()


init_db()


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------
class ProfileCreateRequest(BaseModel):
    name: str
    education: str = ""
    interests: str = ""
    skills: str = ""
    target_role: str = "Data Analyst"
    daily_hours: float = 2.0


class AssessmentSubmission(BaseModel):
    profile_id: Optional[int] = None
    user_id: Optional[str] = Field(default="default_user")
    target_role: Optional[str] = Field(default="Data Analyst & BI")
    daily_hours: Optional[float] = Field(default=2.0, ge=0.5, le=4.0)
    answers: Any = Field(default_factory=dict)
    skills: Any = Field(default_factory=dict)


class RoadmapGenerateRequest(BaseModel):
    assessment_id: Optional[int] = None
    profile_id: Optional[int] = None
    user_id: Optional[str] = Field(default="default_user")
    target_role: Optional[str] = Field(default="Data Analyst & BI")
    daily_hours: Optional[float] = Field(default=2.0, ge=0.5, le=4.0)
    skills: Any = Field(default_factory=dict)


class CareerTwinRequest(BaseModel):
    profile_id: Optional[int] = None
    weeks: int = 4


# ---------------------------------------------------------------------------
# Skill Normalization, Priority & Roadmap Builder
# ---------------------------------------------------------------------------
DEFAULT_SKILLS: Dict[str, int] = {
    "sql": 1,
    "python": 1,
    "excel": 2,
    "power_bi": 1,
    "statistics": 1,
    "data_storytelling": 1,
}


def _level_to_num(val: Any) -> int:
    if isinstance(val, (int, float)):
        return max(0, min(4, int(round(val))))
    s = str(val or "").strip().lower()
    mapping = {
        "new": 0,
        "none": 0,
        "beginner": 1,
        "basic": 1,
        "practising": 2,
        "intermediate": 2,
        "confident": 3,
        "advanced": 3,
        "strong": 4,
        "expert": 4,
    }
    return mapping.get(s, 1)


def normalize_skills_and_answers(answers: Any, skills: Any) -> Dict[str, int]:
    profile = dict(DEFAULT_SKILLS)

    if isinstance(skills, dict):
        for k, v in skills.items():
            key = str(k).strip().lower().replace(" ", "_").replace("-", "_")
            if "power" in key and "bi" in key:
                key = "power_bi"
            elif "story" in key or "present" in key or "insight" in key:
                key = "data_storytelling"
            elif "stat" in key:
                key = "statistics"
            profile[key] = _level_to_num(v)
    elif isinstance(skills, list):
        for item in skills:
            key = str(item).strip().lower().replace(" ", "_").replace("-", "_")
            if key:
                profile[key] = max(profile.get(key, 1), 2)

    if isinstance(answers, dict):
        for k, v in answers.items():
            key = str(k).strip().lower().replace(" ", "_").replace("-", "_")
            profile[key] = _level_to_num(v)
    elif isinstance(answers, list):
        keys_order = [
            "excel",
            "sql",
            "data_storytelling",
            "power_bi",
            "python",
        ]
        for idx, v in enumerate(answers):
            k = keys_order[idx] if idx < len(keys_order) else f"skill_{idx + 1}"
            profile[k] = _level_to_num(v)

    return profile


def compute_learning_priority(skill_profile: Dict[str, int]) -> List[str]:
    ordered = sorted(skill_profile.items(), key=lambda item: (item[1], item[0]))
    return [k for k, _ in ordered]


def build_strict_two_hour_roadmap(
    skill_profile: Dict[str, int],
    priority_order: List[str],
    target_role: str,
    daily_hours: float,
) -> Dict[str, Any]:
    capped_daily_minutes = min(120, max(30, int(round(min(daily_hours, 2.0) * 60))))
    focus_skills = priority_order if priority_order else ["sql", "excel", "python", "power_bi"]

    weeks: List[Dict[str, Any]] = []
    for week_num in range(1, 9):
        primary_skill = focus_skills[(week_num - 1) % len(focus_skills)].replace("_", " ").title()
        secondary_skill = focus_skills[week_num % len(focus_skills)].replace("_", " ").title()
        theory_mins = min(40, capped_daily_minutes // 3)
        practical_mins = max(20, capped_daily_minutes - theory_mins)

        weeks.append(
            {
                "week": week_num,
                "focus_skill": primary_skill,
                "secondary_skill": secondary_skill,
                "daily_minutes": capped_daily_minutes,
                "theory_minutes": theory_mins,
                "practical_minutes": practical_mins,
                "tasks": [
                    f"Learn core {primary_skill} concepts and patterns ({theory_mins} mins/day)",
                    f"Hands-on practical task: build and verify a {primary_skill} exercise using a sample dataset ({practical_mins} mins/day)",
                ],
                "practical_deliverable": f"Week {week_num} {primary_skill} practical artifact & summary notes",
            }
        )

    return {
        "target_role": target_role,
        "duration_weeks": 8,
        "daily_minutes_cap": 120,
        "daily_minutes": capped_daily_minutes,
        "priority_order": focus_skills,
        "weeks": weeks,
    }


def generate_roadmap_with_gemini_or_fallback(
    skill_profile: Dict[str, int],
    priority_order: List[str],
    target_role: str,
    daily_hours: float,
) -> Dict[str, Any]:
    raw_roadmap = build_strict_two_hour_roadmap(
        skill_profile=skill_profile,
        priority_order=priority_order,
        target_role=target_role,
        daily_hours=daily_hours,
    )
    return _run_roadmap_validation_engine(
        raw_roadmap=raw_roadmap,
        skill_profile=skill_profile,
        priority_order=priority_order,
        target_role=target_role,
        daily_hours=daily_hours,
        source="deterministic_engine",
    )


def _run_roadmap_validation_engine(
    raw_roadmap: Dict[str, Any],
    skill_profile: Dict[str, int],
    priority_order: List[str],
    target_role: str,
    daily_hours: float,
    source: str = "deterministic_engine",
) -> Dict[str, Any]:
    validated = validate_and_repair_roadmap(
        roadmap=raw_roadmap,
        skill_profile=skill_profile,
        priority_order=priority_order,
        target_role=target_role,
        daily_hours=daily_hours,
    )
    repaired_roadmap = validated.get("roadmap") if isinstance(validated, dict) and isinstance(validated.get("roadmap"), dict) else raw_roadmap
    validation_meta = {
        "is_valid": bool(validated.get("is_valid", True)) if isinstance(validated, dict) else True,
        "repaired": bool(validated.get("repaired", False)) if isinstance(validated, dict) else False,
        "errors": list(validated.get("errors", [])) if isinstance(validated, dict) else [],
        "warnings": list(validated.get("warnings", [])) if isinstance(validated, dict) else [],
        "validated_weeks_count": len(repaired_roadmap.get("weeks", [])),
    }
    repaired_roadmap["validation"] = validation_meta
    return {
        "roadmap": repaired_roadmap,
        "validation": validation_meta,
        "source": source,
    }


# ---------------------------------------------------------------------------
# Persistence Helpers
# ---------------------------------------------------------------------------
def save_assessment_record(
    user_id: str,
    profile_id: Optional[int],
    score: float,
    level: str,
    answers: Any,
    skills: Any,
) -> int:
    now_str = datetime.utcnow().isoformat()
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO assessments (profile_id, user_id, score, level, answers_json, skills_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                profile_id,
                user_id or "default_user",
                score,
                level,
                json.dumps(answers),
                json.dumps(skills),
                now_str,
            ),
        )
        rec_id = cur.lastrowid
        conn.commit()
        return rec_id
    finally:
        conn.close()


def save_roadmap_record(
    assessment_id: Optional[int],
    user_id: str,
    daily_hours_per_day: float,
    priority_order: List[str],
    roadmap_payload: Dict[str, Any],
    source: str,
) -> int:
    now_str = datetime.utcnow().isoformat()
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO roadmaps (assessment_id, user_id, daily_hours_per_day, priority_order_json, roadmap_json, source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assessment_id,
                user_id or "default_user",
                daily_hours_per_day,
                json.dumps(priority_order),
                json.dumps(roadmap_payload),
                source,
                now_str,
            ),
        )
        rec_id = cur.lastrowid
        conn.commit()
        return rec_id
    finally:
        conn.close()


def get_assessment_by_id(assessment_id: int) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM assessments WHERE id = ?", (assessment_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_latest_assessment(user_id: str = "default_user") -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM assessments WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id or "default_user",),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Health & Profile Endpoints
# ---------------------------------------------------------------------------
@app.get("/")
def root_status() -> Dict[str, Any]:
    return {"status": "ok", "service": "PathPilot AI Backend", "docs": "/docs", "health": "/api/health"}


@app.get("/health")
@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {"status": "ok", "db_path": str(DB_PATH)}


@app.post("/api/profile")
def create_or_update_profile(req: ProfileCreateRequest) -> Dict[str, Any]:
    safe_hrs = round(min(max(float(req.daily_hours or 2.0), 0.5), 4.0), 2)
    now_str = datetime.utcnow().isoformat()
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO profiles (name, education, interests, skills, target_role, daily_hours, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                req.name.strip(),
                req.education.strip(),
                req.interests.strip(),
                req.skills.strip(),
                (req.target_role or "Data Analyst").strip(),
                safe_hrs,
                now_str,
            ),
        )
        profile_id = cur.lastrowid
        conn.commit()
        return {"status": "ok", "profile_id": profile_id}
    finally:
        conn.close()


@app.get("/api/profile/{profile_id}")
def get_profile(profile_id: int) -> Dict[str, Any]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Profile not found.")
        return dict(row)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Assessment Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/assessment")
@app.post("/assessment")
@app.post("/api/assessments")
def submit_assessment(payload: AssessmentSubmission) -> Dict[str, Any]:
    profile_map = normalize_skills_and_answers(payload.answers, payload.skills)
    if isinstance(payload.answers, list) and payload.answers:
        max_pts = len(payload.answers) * 4
        raw_pts = sum(_level_to_num(x) for x in payload.answers)
        score = round((raw_pts / max_pts) * 100, 1) if max_pts else 0.0
    else:
        vals = list(profile_map.values())
        score = round((sum(vals) / (len(vals) * 4)) * 100, 1) if vals else 0.0

    if score >= 75:
        level = "Strong Foundation"
    elif score >= 45:
        level = "Developing"
    else:
        level = "Foundational"

    user_id = payload.user_id or "default_user"
    assessment_id = save_assessment_record(
        user_id=user_id,
        profile_id=payload.profile_id,
        score=score,
        level=level,
        answers=payload.answers,
        skills=profile_map,
    )
    return {
        "status": "ok",
        "assessment_id": assessment_id,
        "user_id": user_id,
        "score": score,
        "level": level,
        "skills": profile_map,
    }


@app.get("/api/assessment/latest")
@app.get("/api/assessments/latest")
def fetch_latest_assessment(user_id: str = "default_user") -> Dict[str, Any]:
    latest = get_latest_assessment(user_id or "default_user")
    if not latest:
        raise HTTPException(status_code=404, detail="No assessment found.")
    return latest


# ---------------------------------------------------------------------------
# Roadmap Endpoints
# ---------------------------------------------------------------------------
def _build_and_save_roadmap(
    assessment_id: Optional[int],
    profile_id: Optional[int],
    user_id: str,
    target_role: str,
    daily_hours: float,
    skills_input: Any,
) -> Dict[str, Any]:
    skill_profile: Dict[str, int] = dict(DEFAULT_SKILLS)
    effective_role = target_role or "Data Analyst & BI"
    effective_hours = float(daily_hours if daily_hours is not None else 2.0)

    if assessment_id is not None:
        rec = get_assessment_by_id(assessment_id)
        if rec:
            try:
                saved_skills = json.loads(rec.get("skills_json") or "{}")
                if isinstance(saved_skills, dict) and saved_skills:
                    skill_profile = normalize_skills_and_answers({}, saved_skills)
            except Exception:
                pass
    elif profile_id is not None:
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            prow = cur.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            if prow:
                prof = dict(prow)
                effective_role = prof.get("target_role") or effective_role
                effective_hours = float(prof.get("daily_hours") or effective_hours)
                raw_skills = [s.strip().lower() for s in (prof.get("skills") or "").split(",") if s.strip()]
                if raw_skills:
                    skill_map = {
                        s: ("intermediate" if ("sql" in s or "excel" in s) else "beginner")
                        for s in raw_skills
                    }
                    skill_profile = normalize_skills_and_answers({}, skill_map)
        finally:
            conn.close()
    else:
        latest = get_latest_assessment(user_id or "default_user")
        if latest:
            try:
                saved_skills = json.loads(latest.get("skills_json") or "{}")
                if isinstance(saved_skills, dict) and saved_skills:
                    skill_profile = normalize_skills_and_answers({}, saved_skills)
            except Exception:
                pass

    if skills_input:
        skill_profile = normalize_skills_and_answers({}, skills_input)

    priority_order = compute_learning_priority(skill_profile)
    safe_hours = round(min(max(effective_hours, 0.5), 2.0), 2)

    gen_result = generate_roadmap_with_gemini_or_fallback(
        skill_profile=skill_profile,
        priority_order=priority_order,
        target_role=effective_role,
        daily_hours=safe_hours,
    )

    roadmap_obj = gen_result["roadmap"]
    validation_meta = gen_result["validation"]
    source = gen_result["source"]

    roadmap_id = save_roadmap_record(
        assessment_id=assessment_id,
        user_id=user_id or "default_user",
        daily_hours_per_day=safe_hours,
        priority_order=priority_order,
        roadmap_payload=roadmap_obj,
        source=source,
    )

    return {
        "status": "ok",
        "roadmap_id": roadmap_id,
        "profile_id": profile_id,
        "user_id": user_id or "default_user",
        "priority_order": priority_order,
        "roadmap": roadmap_obj,
        "validation": validation_meta,
        "source": source,
        "notice": f"Roadmap generated ({source}).",
    }


@app.post("/api/roadmap")
@app.post("/roadmap")
@app.post("/api/generate-roadmap")
def generate_roadmap_endpoint(req: RoadmapGenerateRequest) -> Dict[str, Any]:
    return _build_and_save_roadmap(
        assessment_id=req.assessment_id,
        profile_id=req.profile_id,
        user_id=req.user_id or "default_user",
        target_role=req.target_role or "Data Analyst & BI",
        daily_hours=req.daily_hours if req.daily_hours is not None else 2.0,
        skills_input=req.skills,
    )


@app.post("/api/roadmap/{profile_id}")
def generate_roadmap_for_profile(profile_id: int) -> Dict[str, Any]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        row = cur.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Profile not found.")
        prof = dict(row)
    finally:
        conn.close()

    return _build_and_save_roadmap(
        assessment_id=None,
        profile_id=profile_id,
        user_id=f"profile_{profile_id}",
        target_role=prof.get("target_role") or "Data Analyst",
        daily_hours=float(prof.get("daily_hours") or 2.0),
        skills_input=prof.get("skills") or "",
    )


@app.get("/api/roadmap/latest")
def fetch_latest_roadmap(user_id: str = "default_user") -> Dict[str, Any]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT * FROM roadmaps WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id or "default_user",),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="No roadmap found.")
        data = dict(row)
        try:
            data["roadmap"] = json.loads(data.get("roadmap_json") or "{}")
        except Exception:
            data["roadmap"] = {}
        try:
            data["priority_order"] = json.loads(data.get("priority_order_json") or "[]")
        except Exception:
            data["priority_order"] = []
        return data
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Career Twin & Milestones Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/career-twin")
def simulate_career_twin(req: CareerTwinRequest) -> Dict[str, Any]:
    weeks = max(1, min(int(req.weeks or 4), 24))
    hrs = round(weeks * 14.0, 1)
    return {
        "profile_id": req.profile_id,
        "weeks": weeks,
        "plan_a": {
            "plan": "SQL + Excel Track",
            "estimated_skill_coverage": 68,
            "estimated_study_hours": hrs,
        },
        "plan_b": {
            "plan": "SQL + Excel + Power BI Track",
            "estimated_skill_coverage": 84,
            "estimated_study_hours": round(hrs * 1.15, 1),
        },
        "disclaimer": "Illustrative estimates based on study time and core tool coverage.",
    }


@app.get("/api/milestones/{profile_id}")
def list_milestones(profile_id: int) -> Dict[str, Any]:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute(
            "SELECT id, profile_id, title, created_at FROM milestones WHERE profile_id = ? ORDER BY id DESC",
            (profile_id,),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/milestones/{profile_id}")
def add_milestone(profile_id: int, title: str) -> Dict[str, Any]:
    clean_title = (title or "").strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Milestone title is required.")
    now_str = datetime.utcnow().isoformat()
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO milestones (profile_id, title, created_at) VALUES (?, ?, ?)",
            (profile_id, clean_title, now_str),
        )
        m_id = cur.lastrowid
        conn.commit()
        return {"status": "ok", "id": m_id, "title": clean_title}
    finally:
        conn.close()