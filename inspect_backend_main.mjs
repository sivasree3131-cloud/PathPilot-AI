import fs from "fs";

const mainPath = "backend/app/main.py";
const content = fs.readFileSync(mainPath, "utf8");
const lines = content.split("\n");

console.log(`Total lines in backend/app/main.py: ${lines.length}`);
lines.forEach((line, idx) => {
  if (
    line.includes("@app.") ||
    line.includes("@router.") ||
    line.toLowerCase().includes("roadmap") ||
    idx < 35
  ) {
    console.log(`${idx + 1}: ${line}`);
  }
});
