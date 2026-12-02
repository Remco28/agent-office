import { afterEach, describe, expect, test } from "bun:test";
import {
  closeWork,
  getWork,
  listWork,
  listWorkEvents,
  logChars,
  noteWork,
  openWork,
  openWorkCount,
  pruneLog,
  recentEvents,
  staleWorkIds,
  unclaimedWorkCount,
} from "../src/work";
import { tempDb } from "./helpers";

describe("work log", () => {
  const dbs: ReturnType<typeof tempDb>[] = [];
  afterEach(() => {
    for (const db of dbs) db.close();
    dbs.length = 0;
  });

  test("done is derived from the trail, not stored", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "auth refactor", project: "alpha", author: "freebuff" });
    expect(item.closed).toBe(false);
    expect(listWork(db, { kind: "all" }).map((w) => w.id)).toEqual([item.id]);

    noteWork(db, item.id, { text: "login.ts done, reset.ts next", author: "freebuff" });
    const open = listWork(db, { kind: "all" })[0];
    expect(open.last_note).toBe("login.ts done, reset.ts next");
    expect(open.closed).toBe(false);

    const closed = closeWork(db, item.id, { text: "finished", author: "freebuff" });
    expect(closed.closed).toBe(true);
    // the whole trail is still there: open, note, close
    expect(closed.events).toBe(3);
    expect(listWork(db, { kind: "all" })).toHaveLength(0);
    expect(listWork(db, { kind: "all" }, { includeClosed: true })).toHaveLength(1);
    expect(openWorkCount(db)).toBe(0);
  });

  test("a CLI that stops mid-task leaves open work with a place to pick up", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "photo sort", project: "photos" });
    noteWork(db, item.id, { text: "halfway through 2023, rest untouched" });

    const open = listWork(db, { kind: "project", project: "photos" });
    expect(open).toHaveLength(1);
    expect(open[0].closed).toBe(false);
    expect(open[0].last_note).toBe("halfway through 2023, rest untouched");
    expect(openWorkCount(db)).toBe(1);
  });

  test("appending never rewrites what was already written", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "photos" });
    noteWork(db, item.id, { text: "halfway" });
    const trail = () =>
      db
        .query("SELECT kind, text FROM work_events WHERE work_id = ? ORDER BY id")
        .all(item.id) as { kind: string; text: string }[];
    const before = trail();
    closeWork(db, item.id);
    expect(trail().slice(0, 2)).toEqual(before);
    expect(trail()).toHaveLength(3);
  });

  test("notes and closes are refused once it is closed", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "photos" });
    closeWork(db, item.id);
    expect(() => noteWork(db, item.id, { text: "late" })).toThrow("already closed");
    expect(() => closeWork(db, item.id)).toThrow("already closed");
  });

  test("unknown work is an error, not a new item", () => {
    const db = tempDb();
    dbs.push(db);
    expect(() => noteWork(db, 999, { text: "x" })).toThrow("no work #999");
    expect(() => closeWork(db, 999)).toThrow("no work #999");
    expect(() => openWork(db, { title: "   " })).toThrow("needs a title");
    expect(getWork(db, 999)).toBeNull();
  });

  test("pruning drops the oldest closed work and never open work", () => {
    const db = tempDb();
    dbs.push(db);
    const first = openWork(db, { title: "old finished" });
    closeWork(db, first.id);
    const second = openWork(db, { title: "newer finished" });
    closeWork(db, second.id);
    const live = openWork(db, { title: "still open" });

    // one character over the cap frees exactly the oldest closed item
    expect(pruneLog(db, logChars(db) - 1)).toBe(1);
    expect(getWork(db, first.id)).toBeNull();
    expect(getWork(db, second.id)).not.toBeNull();

    expect(pruneLog(db, 1)).toBe(1);
    expect(getWork(db, second.id)).toBeNull();
    // open work is the handoff, so it survives every prune
    expect(getWork(db, live.id)).not.toBeNull();
  });

  test("the last note carries the signature it was written with", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "M4 container", project: "alpha", author: "opencode" });
    noteWork(db, item.id, { text: "built in a worktree", author: "opencode" });

    const [open] = listWork(db, { kind: "project", project: "alpha" });
    expect(open.last_note).toBe("built in a worktree");
    // stored since the log existed, and dropped by the query until now
    expect(open.last_note_author).toBe("opencode");

    // an unsigned note stays unsigned rather than borrowing the item's author
    noteWork(db, item.id, { text: "something else" });
    expect(listWork(db, { kind: "project", project: "alpha" })[0].last_note_author).toBeNull();
  });

  test("what a project's trail gained since a moment, minus your own work", () => {
    const db = tempDb();
    dbs.push(db);
    openWork(db, { title: "alpha thing", project: "alpha", author: "opencode" });
    const after = new Date(Date.now() + 1000).toISOString();

    expect(recentEvents(db, { project: "alpha", since: after })).toEqual([]);
    const before = new Date(Date.now() - 1000).toISOString();
    expect(recentEvents(db, { project: "alpha", since: before }).map((e) => e.kind)).toEqual([
      "open",
    ]);
    expect(recentEvents(db, { project: "alpha", since: before, excludeAuthor: "opencode" })).toEqual(
      [],
    );
    // no watermark, no question to answer
    expect(recentEvents(db, { project: "alpha" })).toEqual([]);
    expect(recentEvents(db, { project: "beta", since: before })).toEqual([]);
    expect(recentEvents(db, { project: "alpha", since: before })[0]?.title).toBe("alpha thing");
  });

  test("a fresh agent with no visit of its own is shown what happened lately", () => {
    const db = tempDb();
    dbs.push(db);
    openWork(db, { title: "alpha thing", project: "alpha", author: "opencode" });
    openWork(db, { title: "unclaimed thing", author: null });

    // `latest` is the frame for a stranger: the most recent events, each
    // labelled with where it came from, without needing a visit to measure from
    const recent = recentEvents(db, { latest: true });
    expect(recent.map((e) => e.title).sort()).toEqual(["alpha thing", "unclaimed thing"]);
    expect(recent.find((e) => e.title === "alpha thing")?.project).toBe("alpha");
    expect(recent.find((e) => e.title === "unclaimed thing")?.project).toBeNull();

    // a project still narrows it
    expect(recentEvents(db, { project: "alpha", latest: true }).map((e) => e.title)).toEqual([
      "alpha thing",
    ]);
    // and the cap holds
    expect(recentEvents(db, { latest: true, limit: 1 })).toHaveLength(1);
  });

  test("the trail can be read for one project at a time", () => {
    const db = tempDb();
    dbs.push(db);
    openWork(db, { title: "alpha thing", project: "alpha" });
    openWork(db, { title: "beta thing", project: "beta" });
    expect(listWork(db, { kind: "project", project: "alpha" }).map((w) => w.title)).toEqual([
      "alpha thing",
    ]);
    expect(listWork(db, { kind: "all" }).map((w) => w.title).sort()).toEqual([
      "alpha thing",
      "beta thing",
    ]);
    expect(listWork(db, { kind: "project", project: "gamma" })).toEqual([]);
  });

  test("work filed with no project is reachable only by asking for the unclaimed", () => {
    const db = tempDb();
    dbs.push(db);
    openWork(db, { title: "alpha thing", project: "alpha" });
    const orphan = openWork(db, { title: "filed with nobody looking" });

    // A project read cannot see it...
    expect(listWork(db, { kind: "project", project: "alpha" }).map((w) => w.title)).toEqual([
      "alpha thing",
    ]);
    // ...the unclaimed read is the one that can, which is what keeps a handoff
    // that lost its project from being lost for good
    expect(listWork(db, { kind: "unclaimed" }).map((w) => w.id)).toEqual([orphan.id]);
    expect(unclaimedWorkCount(db)).toBe(1);
    expect(listWork(db, { kind: "unclaimed" }, { includeClosed: true })).toHaveLength(1);

    closeWork(db, orphan.id);
    expect(listWork(db, { kind: "unclaimed" })).toEqual([]);
    expect(unclaimedWorkCount(db)).toBe(1);
  });

  test("listWorkEvents returns a bounded chronological trail, including limit=1 and eventless rows", () => {
    const db = tempDb();
    dbs.push(db);
    const item = openWork(db, { title: "long task", project: "alpha", author: "a1" });
    noteWork(db, item.id, { text: "step 1", author: "a1" });
    noteWork(db, item.id, { text: "step 2", author: "a1" });
    noteWork(db, item.id, { text: "step 3", author: "a1" });
    closeWork(db, item.id, { text: "finished", author: "a1" });

    const full = listWorkEvents(db, item.id, 50);
    expect(full.total).toBe(5);
    expect(full.omitted).toBe(0);
    expect(full.events.map((e) => e.text)).toEqual(["long task", "step 1", "step 2", "step 3", "finished"]);

    // Truncation keeps the opening event and the latest tail.
    const bounded = listWorkEvents(db, item.id, 3);
    expect(bounded.total).toBe(5);
    expect(bounded.omitted).toBe(2);
    expect(bounded.events.map((e) => e.text)).toEqual(["long task", "step 3", "finished"]);

    // limit=1 keeps only the opening event (must not hit slice(-0)).
    const one = listWorkEvents(db, item.id, 1);
    expect(one.total).toBe(5);
    expect(one.omitted).toBe(4);
    expect(one.events.map((e) => e.text)).toEqual(["long task"]);

    // Eventless work row succeeds cleanly.
    const bare = db
      .query("INSERT INTO work (title, project, author, created_at) VALUES (?, ?, ?, ?) RETURNING id")
      .get("eventless", "alpha", "a1", "2026-01-01T00:00:00.000Z") as { id: number };
    expect(listWorkEvents(db, bare.id)).toEqual({ events: [], total: 0, omitted: 0 });
  });

  test("staleWorkIds flags open items untouched for 14+ days, clears when noted, and checks past open_work cap", () => {
    const db = tempDb();
    dbs.push(db);
    const now = Date.parse("2026-12-01T12:00:00.000Z");
    const daysAgo = (d: number) => new Date(now - d * 86_400_000).toISOString();

    const oldest = openWork(db, { title: "oldest stale", project: "/p/alpha", author: "a1" });
    const exact14 = openWork(db, { title: "exact 14d", project: "/p/alpha", author: "a1" });
    const fresh = openWork(db, { title: "fresh item", project: "/p/alpha", author: "a1" });
    const closedOld = openWork(db, { title: "closed old", project: "/p/alpha", author: "a1" });
    closeWork(db, closedOld.id, { text: "done", author: "a1" });
    const otherProj = openWork(db, { title: "other proj stale", project: "/p/beta", author: "a1" });

    // 10 newer fresh items so `oldest` sits past BRIEFING_WORK (10).
    for (let i = 0; i < 10; i++) {
      const w = openWork(db, { title: `recent ${i}`, project: "/p/alpha", author: "a1" });
      db.query("UPDATE work SET created_at = ? WHERE id = ?").run(daysAgo(1), w.id);
      db.query("UPDATE work_events SET created_at = ? WHERE work_id = ?").run(daysAgo(1), w.id);
    }

    // Eventless stale row uses work.created_at fallback.
    const eventless = db
      .query("INSERT INTO work (title, project, author, created_at) VALUES (?, ?, ?, ?) RETURNING id")
      .get("eventless old", "/p/alpha", "a1", daysAgo(20)) as { id: number };

    for (const [id, d] of [
      [oldest.id, 30],
      [exact14.id, 14],
      [fresh.id, 5],
      [closedOld.id, 40],
      [otherProj.id, 40],
    ] as const) {
      db.query("UPDATE work SET created_at = ? WHERE id = ?").run(daysAgo(d), id);
      db.query("UPDATE work_events SET created_at = ? WHERE work_id = ?").run(daysAgo(d), id);
    }

    // Oldest touched first, including the eventless row and items past the top-10 preview.
    expect(staleWorkIds(db, "/p/alpha", now)).toEqual([oldest.id, eventless.id, exact14.id]);
    // Unscoped returns nothing.
    expect(staleWorkIds(db, null, now)).toEqual([]);

    // Adding a note refreshes last_at and naturally clears staleness.
    noteWork(db, exact14.id, { text: "still paused per Frank", author: "a1" });
    db.query("UPDATE work_events SET created_at = ? WHERE work_id = ? AND kind = 'note'").run(
      daysAgo(0),
      exact14.id,
    );
    expect(staleWorkIds(db, "/p/alpha", now)).toEqual([oldest.id, eventless.id]);
  });
});
