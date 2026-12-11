import { canonicalizeProjects } from "./rekey";
import { goneProjects, moveProject, recordProject } from "./moves";
import { openDb } from "./db";
import { startSidecar, type Embedder } from "./embed";
import {
  backfillEmbeddings,
  countMemories,
  countMissingEmbeddings,
  FORGOTTEN_NOTE,
  forgetMemoryInScope,
  globalMemoryNote,
  listMemories,
  listMemoriesInScope,
  remember,
  searchDetailed,
  taskContext,
  type SearchResult,
} from "./memory";
import {
  beginSession,
  briefing,
  claimIdentity,
  normalizeAuthor,
  pruneSessions,
  listSessions,
  peekSession,
  resolveScope,
} from "./session";
import { closeIssue, getIssue, listIssues, noteIssue, openIssue } from "./issues";
import { closeWork, getWork, listWork, listWorkEvents, noteWork, openWork, type WorkRead } from "./work";
import { listTools, removeTool, upsertTool } from "./tools";
import { listSkills } from "./skills";
import { createSkillSearch } from "./skill-search";
import {
  NO_PROJECT_NOTE,
  NO_PROJECT_MEMORY_ERROR,
  UNCLAIMED_WORK_NOTE,
  UNCLAIMED_WRITE_NOTE,
  normalizeProject,
  projectsDir,
  withProjectMemo,
} from "./scope";
import { fileStats, embedderState, queryStore, serviceWarnings, type Warning } from "./stats";
import { dbPath, detectPython, logPath, MODEL_NAME, port, skillsDir } from "./paths";

export type Office = {
  stop: () => void;
  port: number;
};

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function fail(err: unknown): Response {
  const message = err instanceof Error ? err.message : String(err);
  return json({ error: message }, 400);
}

/**
 * Why a read came back empty. "Nothing relevant here" and "you never said where
 * you are" are different answers, and an agent that cannot tell them apart
 * will conclude the office is empty when it is only unscoped.
 */
function emptyNote(result: SearchResult, project: string | null): string {
  if (!project) return NO_PROJECT_NOTE;
  if (result.searched) return `nothing relevant — ${result.searched} memories in scope`;
  return "nothing stored yet";
}

async function readBody(req: Request): Promise<Record<string, unknown>> {
  try {
    const data = await req.json();
    return data && typeof data === "object" ? (data as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

function str(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function scopeMismatchError(
  kind: "work" | "memory",
  id: number,
  owner: string | null,
  caller: string | null,
): string {
  const ownerLabel = owner ?? (kind === "work" ? "unclaimed" : "no project");
  const callerLabel = caller ?? "no project";
  return (
    `${kind} #${id} belongs to ${ownerLabel}, not ${callerLabel}. ` +
    "One agent works in one repository; leave it for an agent there, or tell the human"
  );
}

export function serve(opts?: { embedder?: Embedder; port?: number }): Office {
  const db = openDb();
  // Before the first request, so no read ever sees an old spelling of a key.
  // Here rather than in openDb: the desk and tests open databases too, and
  // this asks git about every stored key. A failure changes nothing.
  try {
    const rekey = canonicalizeProjects(db);
    const count = Object.keys(rekey.renamed).length;
    if (count) console.error(`office: renamed ${count} project key(s) to today's form`, rekey.renamed);
    if (rekey.unmapped.length) {
      console.error(`office: project names with no folder in ${projectsDir()}, left as they are:`, rekey.unmapped);
    }
  } catch (err) {
    console.error("office: project key rename failed, nothing changed:", err);
  }
  const embedder = opts?.embedder ?? startSidecar();
  const searchSkills = createSkillSearch(embedder);
  const listen = opts?.port ?? port();
  const startedAt = new Date().toISOString();

  const backfill = async () => {
    try {
      await backfillEmbeddings(db, embedder);
    } catch (err) {
      console.error("office backfill:", err);
    }
  };

  const waitReady = async () => {
    for (let i = 0; i < 200; i++) {
      if (embedder.ready) {
        await backfill();
        return;
      }
      await Bun.sleep(100);
    }
  };
  void waitReady();

  const warnings = (): Warning[] => {
    const state = embedderState({
      daemonUp: true,
      ready: embedder.ready,
      startedAt,
    });
    return serviceWarnings({
      daemonUp: true,
      embedder: state,
      embedderError: embedder.lastError,
      store: {
        memories: countMemories(db),
        missingEmbeddings: countMissingEmbeddings(db),
      },
    });
  };

  const server = Bun.serve({
    hostname: "127.0.0.1",
    port: listen,
    fetch(req) {
      return withProjectMemo(() => handle(req));
    },
  });

  async function handle(req: Request): Promise<Response> {
    const url = new URL(req.url);
    const path = url.pathname;

    if (req.method === "GET" && (path === "/health" || path === "/status" || path === "/")) {
      const files = fileStats(dbPath());
      const stats = queryStore(db);
      return json({
        ok: true,
        name: "agent-office",
        memories: countMemories(db),
        missing_embeddings: stats.missingEmbeddings,
        last_write: stats.lastWrite,
        work: { open: stats.workOpen, total: stats.workTotal },
        tools: stats.tools,
        log_chars: stats.logChars,
        // Every session the machine remembers, newest check-in first.
        sessions: listSessions(db).map((session) => ({
          project: session.project,
          author: session.author,
          since: session.updated_at,
        })),
        embedder: embedder.ready,
        embedder_error: embedder.lastError,
        model: MODEL_NAME,
        python: detectPython(),
        log_path: logPath(),
        port: listen,
        pid: process.pid,
        started_at: startedAt,
        db: files,
      });
    }

    if (req.method === "POST" && path === "/checkpoint") {
      db.exec("PRAGMA wal_checkpoint(TRUNCATE)");
      return json({ ok: true, db: fileStats(dbPath()) });
    }

    if (req.method === "GET" && path === "/list") {
      const limit = Number(url.searchParams.get("limit") ?? 20);
      const project = url.searchParams.get("project");
      return json({
        memories: project
          ? listMemoriesInScope(db, limit, project)
          : listMemories(db, limit),
      });
    }

    if (req.method === "POST" && path === "/begin") {
      const body = await readBody(req);
      const project = str(body.project);
      const cwdProject = str(body.cwd_project);
      // A read-only visit is the same briefing with the door left shut: the
      // caller's check-in mark is read, never moved, and no row is written.
      // It exists so an agent told not to modify state can still come in.
      const readonly = body.readonly === true;
      // The office manager role was removed (27 Oct 2026). Refused, not
      // ignored: an ignored claim looks exactly like one that worked.
      if (str(body.role)) {
        return json({ error: "the office manager role was removed (27 Oct 2026): drop --role and OFFICE_ROLE" }, 400);
      }
      // The project is this call's --project, else the repository the caller
      // runs in (sent separately, as cwd_project), else none.
      // The row this call replaces is the watermark, so it is read first.
      // A bare name becomes a numbered run (`codex` -> `codex-4821`); a
      // numbered name resumes. A peek writes nothing, so it mints nothing.
      const identity = readonly
        ? { author: normalizeAuthor(str(body.author)), minted: false }
        : claimIdentity(db, str(body.author));
      const author = identity.author;
      if (!readonly) pruneSessions(db, author);
      let previous;
      try {
        ({ previous } = readonly
          ? peekSession(db, { project, author })
          : beginSession(db, { project, author, cwdProject }));
      } catch (err) {
        return fail(err);
      }
      // A check-in records its project's git fingerprint (once), so that if
      // this folder is ever moved the office can recognise it.
      const checkedIn = project ? normalizeProject(project) : cwdProject ? normalizeProject(cwdProject) : null;
      if (!readonly && checkedIn?.startsWith("/")) recordProject(db, checkedIn);
      // Passing the declaration in is what makes the briefing report the
      // scope this call named, and the advice it gives match.
      const result = await briefing(db, embedder, {
        since: previous?.updated_at ?? null,
        declared: { project, author },
        cwdProject,
        projectBefore: previous?.project ?? null,
        readonly,
        minted: identity.minted,
        // Looked at by the caller, in the folder it runs in; see the CLI.
        sectionStale: body.section_stale === true,
      });
      // Warnings go near the top: a reader that cuts a long briefing short
      // must still learn that the embedder is down.
      const { ok, banner, ...rest } = result;
      return json({ ok, banner, warnings: warnings(), ...rest });
    }

    // Projects whose folder is not found. Its own route, not part of /health:
    // every command checks /health, and this stats every stored folder.
    if (req.method === "GET" && path === "/projects/gone") {
      return json({ ok: true, gone_projects: goneProjects(db) });
    }

    // Bring a moved project's notes to its new folder. Only ever on request;
    // the office never decides a move by itself (src/moves.ts).
    if (req.method === "POST" && path === "/move") {
      const body = await readBody(req);
      const from = str(body.from);
      if (!from) return json({ error: "move needs the old folder: office move <old path>" }, 400);
      const target = str(body.project) ?? str(body.cwd_project);
      if (!target) {
        return json({ error: "no project to move into: run it inside the new folder, or pass --project <path>" }, 400);
      }
      const result = moveProject(db, normalizeProject(from), normalizeProject(target));
      if (!result.ok) return json({ error: result.reason }, 400);
      return json({ ok: true, from: normalizeProject(from), to: normalizeProject(target), moved: result.moved });
    }

    if (req.method === "POST" && path === "/remember") {
      const body = await readBody(req);
      const content = String(body.content ?? "").trim();
      if (!content) return json({ error: "content required" }, 400);
      const tags = Array.isArray(body.tags) ? body.tags.map((t) => String(t)) : [];
      const scope = resolveScope(db, {
        project: str(body.project),
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      // A memory with no project and not --global is one no read returns, so
      // it is refused at the door rather than stored and lost.
      if (!scope.project && str(body.scope) !== "global") {
        return json({ error: NO_PROJECT_MEMORY_ERROR }, 400);
      }
      try {
        const memory = await remember(db, embedder, {
          content,
          tags,
          project: scope.project,
          author: scope.author,
          scope: str(body.scope),
          source: str(body.source),
        });
        void backfill();
        return json({
          ok: true,
          memory,
          // Said at the moment of writing, because nothing else pushes back:
          // every check-in in every project is handed this memory.
          note: memory.scope === "global" ? globalMemoryNote(db, memory.id) : null,
          project_source: scope.project_source,
          scope_note: scope.scope_note,
          author_source: scope.author_source,
        });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && (path === "/search" || path === "/context" || path === "/context/task")) {
      const body = await readBody(req);
      const q = String(body.q ?? body.query ?? "");
      const limit = Number(body.limit ?? 8);
      const project = str(body.project);
      const scope = resolveScope(db, {
        project,
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      if (path === "/context/task") {
        if (!q.trim()) return fail("task description required");
        const result = await taskContext(db, embedder, q, limit, { project: scope.project });
        return json({
          ...result,
          project_source: scope.project_source,
          scope_note: scope.scope_note,
          note: !scope.project && !result.hits.length ? [NO_PROJECT_NOTE, result.note].join(" ") : result.note,
        });
      }
      const result = await searchDetailed(db, embedder, q, limit, {
        project: scope.project,
      });
      const skills = await searchSkills(skillsDir(), q, limit);
      return json({
        ...result,
        ...skills,
        project_source: scope.project_source,
        scope_note: scope.scope_note,
        note: result.hits.length || skills.skill_hits.length ? null : emptyNote(result, scope.project),
      });
    }

    if (req.method === "POST" && path === "/forget") {
      const body = await readBody(req);
      const id = Number(body.id);
      if (!Number.isInteger(id) || id <= 0) return json({ error: "id required" }, 400);
      const scope = resolveScope(db, {
        project: str(body.project),
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      const res = forgetMemoryInScope(db, id, scope.project);
      if (res.status === "out_of_scope") {
        return json({ error: scopeMismatchError("memory", id, res.memory.project, scope.project) }, 400);
      }
      if (res.status === "missing") {
        return json({ ok: false, id, forgotten: null, note: null });
      }
      return json({
        ok: true,
        id,
        forgotten: res.memory,
        note: FORGOTTEN_NOTE,
        scope_note: scope.scope_note,
      });
    }

    if (req.method === "GET" && path === "/tools") {
      return json({ tools: listTools(db) });
    }

    if (req.method === "GET" && path === "/skills") {
      return json(listSkills(skillsDir()));
    }

    if (req.method === "POST" && path === "/tools") {
      const body = await readBody(req);
      try {
        const tool = upsertTool(db, {
          name: String(body.name ?? ""),
          summary: String(body.summary ?? ""),
          usage: str(body.usage),
          notes: str(body.notes),
        });
        return json({ ok: true, tool });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && path === "/tools/remove") {
      const body = await readBody(req);
      return json({ ok: removeTool(db, String(body.name ?? "")), name: body.name });
    }

    if (req.method === "GET" && path === "/work") {
      const scope = resolveScope(db, {
        project: url.searchParams.get("project"),
        author: url.searchParams.get("author"),
        cwdProject: url.searchParams.get("cwd_project"),
      });
      // The whole trail is asked for by name (`office work log`), the same
      // kind of read as `office list`. Everything else is scoped: what this
      // project left unfinished, or — with no project — the items filed with
      // no project, which are nobody's and so cannot be lent to the wrong
      // project the way an unscoped list was.
      const trailing = url.searchParams.get("read") === "trail";
      const read: WorkRead = trailing
        ? { kind: "all" }
        : scope.project
          ? { kind: "project", project: scope.project }
          : { kind: "unclaimed" };
      return json({
        work: listWork(db, read, {
          includeClosed: url.searchParams.get("all") === "1",
          limit: Number(url.searchParams.get("limit") ?? 20),
        }),
        project: scope.project,
        project_source: scope.project_source,
        scope_note: scope.scope_note,
        read: read.kind,
        note: read.kind === "unclaimed" ? UNCLAIMED_WORK_NOTE : null,
      });
    }

    if (req.method === "POST" && path === "/work/open") {
      const body = await readBody(req);
      const scope = resolveScope(db, {
        project: str(body.project),
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      try {
        const item = openWork(db, {
          title: String(body.title ?? ""),
          project: scope.project,
          author: scope.author,
        });
        const unclaimed = item.project === null;
        return json({
          ok: true,
          work: item,
          project_source: scope.project_source,
          scope_note: scope.scope_note,
          unclaimed,
          note: unclaimed ? UNCLAIMED_WRITE_NOTE : null,
        });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && path === "/work/note") {
      const body = await readBody(req);
      try {
        const text = String(body.text ?? "").trim();
        if (!text) return fail(new Error("note needs text"));
        const id = Number(body.id);
        const scope = resolveScope(db, {
          project: str(body.project),
          author: str(body.author),
          cwdProject: str(body.cwd_project),
        });
        const existing = getWork(db, id);
        if (!existing) return fail(new Error(`no work #${id}`));
        if (existing.project !== scope.project) {
          return json({ error: scopeMismatchError("work", id, existing.project, scope.project) }, 400);
        }
        const item = noteWork(db, id, {
          text,
          author: scope.author,
        });
        return json({ ok: true, work: item, scope_note: scope.scope_note });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && path === "/work/close") {
      const body = await readBody(req);
      try {
        const id = Number(body.id);
        const scope = resolveScope(db, {
          project: str(body.project),
          author: str(body.author),
          cwdProject: str(body.cwd_project),
        });
        const existing = getWork(db, id);
        if (!existing) return fail(new Error(`no work #${id}`));
        if (existing.project !== scope.project) {
          return json({ error: scopeMismatchError("work", id, existing.project, scope.project) }, 400);
        }
        const item = closeWork(db, id, {
          text: str(body.text) ?? undefined,
          author: scope.author,
        });
        return json({ ok: true, work: item, scope_note: scope.scope_note });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && path === "/work/get") {
      const body = await readBody(req);
      const scope = resolveScope(db, {
        project: str(body.project),
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      const id = Number(body.id);
      const item = Number.isInteger(id) && id > 0 ? getWork(db, id) : null;
      if (!item || item.project !== scope.project) {
        return json({ work: null, events: [], events_total: 0, events_omitted: 0 });
      }
      const rawLimit = typeof body.limit === "number" ? body.limit : undefined;
      const trail = listWorkEvents(db, item.id, rawLimit);
      return json({
        work: item,
        events: trail.events,
        events_total: trail.total,
        events_omitted: trail.omitted,
      });
    }

    if (req.method === "GET" && path === "/issues") {
      return json({
        issues: listIssues(db, {
          includeClosed: url.searchParams.get("all") === "1",
          limit: Number(url.searchParams.get("limit") ?? 20),
        }),
      });
    }

    if (req.method === "POST" && path === "/issues/open") {
      const body = await readBody(req);
      // The project is where this surfaced, taken the way any write takes it.
      // It is context for whoever triages — an issue with none is not
      // unclaimed, because issues belong to the office, not to a project.
      const scope = resolveScope(db, {
        project: str(body.project),
        author: str(body.author),
        cwdProject: str(body.cwd_project),
      });
      try {
        const issue = openIssue(db, {
          title: String(body.title ?? ""),
          project: scope.project,
          author: scope.author,
        });
        return json({
          ok: true,
          issue,
          project_source: scope.project_source,
          scope_note: scope.scope_note,
        });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && (path === "/issues/note" || path === "/issues/close")) {
      const body = await readBody(req);
      const input = { text: String(body.text ?? ""), author: normalizeAuthor(str(body.author)) };
      try {
        const issue =
          path === "/issues/note"
            ? noteIssue(db, Number(body.id), input)
            : closeIssue(db, Number(body.id), input);
        return json({ ok: true, issue });
      } catch (err) {
        return fail(err);
      }
    }

    if (req.method === "POST" && path === "/issues/get") {
      const body = await readBody(req);
      return json({ issue: getIssue(db, Number(body.id)) });
    }

    return json({ error: "not found" }, 404);
  }

  console.error(`${startedAt} office listening on 127.0.0.1:${server.port} (pid ${process.pid})`);

  return {
    port: server.port!,
    stop() {
      embedder.close();
      server.stop(true);
      db.close();
    },
  };
}
