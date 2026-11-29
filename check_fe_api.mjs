import fs from "fs";
import path from "path";

const feDir = "frontend";
function walk(dir) {
  if (!fs.existsSync(dir)) {
    console.log("MISSING_DIR:", dir);
    return;
  }
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory() && entry.name !== "node_modules" && entry.name !== "dist") {
      walk(full);
    } else if (entry.isFile() && /\.(jsx?|tsx?|json|html)$/i.test(entry.name)) {
      const txt = fs.readFileSync(full, "utf8");
      if (txt.includes("start the backend first") || txt.includes("8000") || txt.includes("8001") || txt.includes("/api/")) {
        console.log("=== MATCH:", full);
        txt.split("\n").forEach((l, i) => {
          if (/backend|8000|8001|\/api\/|Not Found/i.test(l)) {
            console.log(`  ${i + 1}: ${l.trim()}`);
          }
        });
      }
    }
  }
}
walk(feDir);
