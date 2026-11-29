import sqlite3

conn = sqlite3.connect("pathpilot.db")
cur = conn.cursor()

for tbl in ("assessments", "roadmaps"):
    cols = [r[1] for r in cur.execute(f"PRAGMA table_info({tbl})").fetchall()]
    if cols and "user_id" not in cols:
        cur.execute(f"ALTER TABLE {tbl} ADD COLUMN user_id TEXT NOT NULL DEFAULT 'default_user'")

conn.commit()
print("ASSESSMENTS_COLS:", [r[1] for r in cur.execute("PRAGMA table_info(assessments)").fetchall()])
print("ROADMAPS_COLS:", [r[1] for r in cur.execute("PRAGMA table_info(roadmaps)").fetchall()])
conn.close()
