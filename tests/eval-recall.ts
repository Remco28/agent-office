// Run separately from bun test. Uses the installed model and synthetic notes only.
import { openDb } from "../src/db";
import { dot, startSidecar } from "../src/embed";
import { countMissingEmbeddings, remember, searchDetailed, taskContext } from "../src/memory";
import { MODEL_NAME, minSimilarity } from "../src/paths";

// Each row fixes a decision, a reason, a later task and a literal lookup.
const cases = [
  ["Set QUEUE_LIMIT to 20.", "During imports this prevents a burst of jobs from exhausting worker memory.", "Bulk upload runs out of RAM", "QUEUE_LIMIT"],
  ["Use --dry-run first.", "Preview file deletions before a cleanup so we can catch the wrong directory.", "Check what would be removed by pruning old files", "--dry-run"],
  ["Keep buildIndex single threaded.", "Parallel writers corrupt the catalog during rebuilds.", "Investigate damaged search data after concurrent updates", "buildIndex"],
  ["Keep docs/guide.md in the release.", "Offline installers need a local manual when the network is down.", "Help users read setup instructions without internet", "docs/guide.md"],
  ["Never round invoice_total.", "Payment reconciliation needs the exact amount to match bank statements.", "Explain a one cent mismatch in billing", "invoice_total"],
  ["Rotate signing-key every month.", "Short lived credentials limit exposure if a release token leaks.", "What is the response to a compromised publishing secret?", "signing-key"],
  ["Prefer UTC in audit.csv.", "During daylight saving changes a local timestamp can describe two events.", "Repeated hour in the export when clocks fall back", "audit.csv"],
  ["Leave retryCount at zero.", "Retrying a failed checkout can charge the customer twice.", "Prevent duplicate credit card transactions", "retryCount"],
  ["Run pixel-diff on Linux.", "Other platforms render fonts differently and cause false screenshot failures.", "Why do visual tests fail on the Mac?", "pixel-diff"],
  ["Keep /health/live public.", "An unauthenticated load balancer probes this route to decide if a host can receive traffic.", "Servers disappear from the pool after enabling login", "/health/live"],
  ["Exclude .cache from backups.", "Restoring stale thumbnails can show photos that were already deleted.", "Old pictures reappear after disaster recovery", ".cache"],
  ["Use --no-color in CI.", "Escape sequences make the build log unreadable in plain text viewers.", "Strange characters in automated test output", "--no-color"],
];
const negatives = [
  "Start a new exercise routine", "Compare bank holiday calendars", "Water a plant twice a week",
  "Plan a camping trip", "Organize a local book club", "Order a new credit card design",
  "Where do daylight hours last longest?", "Preview a music album", "Choose a Linux desktop wallpaper",
  "Check my internet download speed", "Find public tennis courts", "Make a month of meal plans",
];
const project = "/synthetic";
process.env.HF_HUB_OFFLINE = "1";
const model = startSidecar();

async function encode(text: string) {
  const vector = await model.encode(text);
  if (!vector) throw new Error(model.lastError ?? "No embedding");
  return vector;
}

async function evaluate(variant: "short" | "padded" | "reason") {
  const db = openDb(":memory:");
  try {
    const targets: { id: number; literal: string; task: string; similarity: number }[] = [];
    for (const [decision, reason, task, literal] of cases) {
      const filler = " We discussed this point together and agreed to keep the decision on record.";
      const content = variant === "short" ? decision : decision + (variant === "reason" ? " " + reason : filler);
      const { id } = await remember(db, model, { project, content });
      const similarity = dot(await encode(content), await encode(task));
      targets.push({ id, literal, task, similarity });
    }
    if (countMissingEmbeddings(db)) throw new Error("Incomplete fixture embeddings");
    async function measure(search: typeof searchDetailed | typeof taskContext) {
      async function lookup(q: string) {
        const result = await search(db, model, q, 3, { project });
        if (model.lastError) throw new Error(model.lastError);
        return result.hits;
      }
      const missed = [], literalMisses = [], noise = [];
      for (const { id, literal, task } of targets) {
        if (!(await lookup(task)).some(hit => hit.id === id)) missed.push(literal);
        if ((await lookup(literal))[0]?.id !== id) literalMisses.push(literal);
      }
      for (const q of negatives) if ((await lookup(q)).length) noise.push(q);
      return { found: cases.length - missed.length, missed, literalMisses, noise };
    }
    const cosine = targets.map(t => +t.similarity.toFixed(3));
    return { variant, cosine, mean: cosine.reduce((a, b) => a + b, 0) / cases.length,
      broad: await measure(searchDetailed), compact: await measure(taskContext) };
  } finally {
    db.close();
  }
}

try {
  console.log(JSON.stringify({ model: MODEL_NAME, floor: minSimilarity(), tasks: cases.length,
    negatives: negatives.length, results: [await evaluate("short"), await evaluate("padded"), await evaluate("reason")] }, null, 2));
} finally {
  model.close();
}
