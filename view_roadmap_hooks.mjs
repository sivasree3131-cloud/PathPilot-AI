import fs from "fs";

const lines = fs.readFileSync("backend/app/main.py", "utf8").split("\n");
console.log("=== 300-405 ===");
for (let i = 299; i < Math.min(405, lines.length); i++) {
  console.log(`${i + 1}: ${lines[i]}`);
}
console.log("=== 545-660 ===");
for (let i = 544; i < Math.min(660, lines.length); i++) {
  console.log(`${i + 1}: ${lines[i]}`);
}
