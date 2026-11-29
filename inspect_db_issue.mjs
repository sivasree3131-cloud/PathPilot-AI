import fs from "fs";

const lines = fs.readFileSync("backend/app/main.py", "utf8").split("\n");
lines.forEach((l, i) => {
  if (
    l.includes("DB_PATH") ||
    l.includes("sqlite3.connect") ||
    l.includes("def init_db") ||
    l.includes("def get_latest_assessment") ||
    l.includes("startup") ||
    l.includes("lifespan")
  ) {
    console.log(`${i + 1}: ${l}`);
  }
});

console.log("=== Lines around init_db ===");
const initIdx = lines.findIndex(l => l.includes("def init_db"));
if (initIdx >= 0) {
  for (let i = Math.max(0, initIdx - 5); i < Math.min(lines.length, initIdx + 35); i++) {
    console.log(`${i + 1}: ${lines[i]}`);
  }
}
