import fs from "fs";

console.log("=== frontend/src/App.jsx (1..45) ===");
const feLines = fs.readFileSync("frontend/src/App.jsx", "utf8").split("\n");
feLines.slice(0, 45).forEach((l, i) => console.log(`${i + 1}: ${l}`));

console.log("=== backend/app/main.py routes ===");
const beLines = fs.readFileSync("backend/app/main.py", "utf8").split("\n");
beLines.forEach((l, i) => {
  if (/^\s*@(app|router)\.(get|post|put|delete|patch)/.test(l) || /^\s*def |^\s*async def /.test(l)) {
    console.log(`${i + 1}: ${l.trim()}`);
  }
});
