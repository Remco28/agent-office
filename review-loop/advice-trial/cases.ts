// Run with Bun 1.3.13 from the recorded checkout. No daemon or learned model.
process.env.OFFICE_MODEL = "all-MiniLM-L6-v2";
process.env.OFFICE_MIN_SIM = "0.30";
const { openDb } = await import("../../src/db");
const { remember, taskContext } = await import("../../src/memory");
type Row = [body: string, cosine: number | null, tags?: string[]];
type Case = [query: string, rows: Row[], expected: string, limit?: number];
const cases: Case[] = process.argv.includes("--harder") ? (await import("./harder")).harder : [
  ["--no", [["Use --no-cache.", 0.12]], ""],
  ["run --dry-run", [["Invoke --dry-run.", 0.06], ["run tests", 0.84]], "2,1"],
  ["OFFICE_HOME", [["Set office_home", 0.08]], "1"],
  ["buildIndex", [["use buildIndex() now", 0.04]], "1"],
  ["signed", [["Signing certificates", 0.23]], ""],
  ["policy", [["Store policies locally", 0.26]], "1"],
  ["résumé", [["Save resume draft", 0.25]], ""],
  ["previews", [["Rotate keys", 0.22, ["preview"]]], "1"],
  ["billing plan", [["plan a garden", 0.19996]], ""],
  ["billing plan", [["plan a garden", 0.19994]], "1"],
  ["user preferences", [["defaults", 0.29999]], "1"],
  ["write results", [["cached outputs", 0.30], ["write files", 0.29]], "2,1"],
  ["api/v2", [["Read /api/v2 in docs", 0.07]], "1"],
  ["docs/guide.md", [["Open (docs/guide.md).", 0.09]], "1"],
  ["--global", [["Use --global=true", 0.01], ["--global-cache", 0.15]], "1,2"],
  ["CI", [["Skip CI.", 0.14], ["ci", 0.55]], "1,2", 1.9],
  ["backup", [["Backups", null], ["backup", 0.1]], "1"],
  ["IDs", [["IDs", 0.07]], "1"],
  ["notes", [["notes", 0.18], ["notes", 0.25], ["write notes", 0.46]], "3,2"],
  ["store", [["a".repeat(1498), 0.83], ["🦉x", 0.77], ["ok", 0.6]], "1,2"],
  ["restore", [["b".repeat(1501), 0.8], ["backup", 0.7], ["photo", 0.4]], "2", 0],
  ["tags", [["release", 0.3, ["tags"]], ["tags", 0.35], ["draft", 0.9]], "2,1,3"],
  ["--by", [["set --by", null], ["by hand", null]], "1,2"],
  ["C++", [["C++ guide", 0.05]], ""],
];
if (process.argv.includes("--packet")) {
  for (const [i, [q, rows, expected, limit]] of cases.entries()) {
    const display = JSON.stringify(rows).replace(/(a{1498}|b{1501})/g, s => s[0] + " repeated " + s.length + " times");
    console.log([i+1, JSON.stringify(q), display, limit ?? 3, expected || "empty"].join(" | "));
  }
} else {
  const results = [];
  for (const [i, [query, rows, expected, limit]] of cases.entries()) {
    const db = openDb(":memory:");
    try {
      let cosine = 1;
      const embedder = {
        ready: true, dim: 2, lastError: null, close() {},
        async encode() { return new Float32Array([cosine, Math.sqrt(1 - cosine ** 2)]); },
      };
      for (const [content, value, tags] of rows) {
        cosine = value ?? 0;
        await remember(db, value === null ? null : embedder, { project: "/trial", content, tags });
      }
      cosine = 1;
      const { hits } = await taskContext(db, embedder, query, limit, { project: "/trial" });
      const actual = hits.map(h => h.id).join(",");
      results.push({ id: i+1, actual, verdict: actual === expected ? "Y" : "N" });
    } finally { db.close(); }
  }
  console.log(JSON.stringify(results, null, 2));
}
