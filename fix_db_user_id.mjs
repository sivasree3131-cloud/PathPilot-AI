import fs from "fs";

const mainPath = "backend/app/main.py";
let src = fs.readFileSync(mainPath, "utf8");

const migrationSnippet = `
def _ensure_user_id_columns(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()
    for tbl in ("assessments", "roadmaps"):
        try:
            cols = [row[1] for row in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
            if cols and "user_id" not in cols:
                cur.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id TEXT NOT NULL DEFAULT 'default_user'")
        except Exception:
            pass
    conn.commit()
`;

if (!src.includes("_ensure_user_id_columns")) {
  src = src.replace(
    "def init_db() -> None:",
    migrationSnippet + "\n\ndef init_db() -> None:"
  );
  src = src.replace(
    "conn.commit()\n    conn.close()",
    "_ensure_user_id_columns(conn)\n    conn.commit()\n    conn.close()"
  );
}

fs.writeFileSync(mainPath, src, "utf8");
console.log("ADDED_USER_ID_MIGRATION");
