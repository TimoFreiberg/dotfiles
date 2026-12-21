import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";
import { z } from "zod";

interface CommitInfo {
  changeId: string;
  shortCommit: string;
  fullCommit: string;
  author: string;
  ago: string;
  subject: string;
  body?: string;
}

interface DiffSummary {
  commitCount: number;
  fileCount: number;
  additions: number;
  deletions: number;
}

interface ReviewComment {
  id: string;
  viewId: string;
  commitId: string;
  file: string;
  side: "old" | "new";
  line: number;
  body: string;
  codePreview: string;
}

interface DiffSession {
  diffId: string;
  draftKey: string;
  repo: string;
  workspace: string;
  repoName: string;
  mode: "revset" | "endpoints";
  from?: string;
  to?: string;
  range: string;
  commits: CommitInfo[];
  commitsTruncated?: boolean;
  summary: DiffSummary;
  empty?: boolean;
}

interface RenderedFile {
  id: string;
  path: string;
  oldPath: string;
  newPath: string;
  fileUri: string | null;
  status: "A" | "M" | "D" | "R" | "C";
  additions: number;
  deletions: number;
  collapsed: boolean;
  emptyReason: string;
  rowsHtml: string;
}

interface DiffView {
  viewId: string;
  layout: "unified" | "split";
  commit: CommitInfo | null;
  files: RenderedFile[];
}

const app = new App({ name: "jj-diff", version: "0.1.0" }, {});

const MAX_CLIENT_VIEWS = 6;
let session: DiffSession | null = null;
let sessionGen = 0;
let viewReqGen = 0;
let draftGen = 0;
let activeViewId = "all";
let layoutMode: "unified" | "split" = "unified";
const viewCache = new Map<string, DiffView>();
const viewedFiles = new Set<string>(); // keyed by `${viewId}:${path}`
let comments: ReviewComment[] = [];
let canMessage = false;
let canUpdateContext = false;
let contextAttached = false;
let inFlightSend = false;
let reviewError = "";
let toastTimer: ReturnType<typeof setTimeout> | null = null;
let lastToolArgs: { repo?: string; range?: string; from?: string; to?: string } = {};
let saveChain: Promise<void> = Promise.resolve();
let contextChain: Promise<void> = Promise.resolve();

const root = document.getElementById("app")!;

function esc(s: string): string {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function applyTheme(theme?: string) {
  if (!theme) return;
  applyDocumentTheme(theme as "light" | "dark");
  document.documentElement.classList.toggle("light", theme === "light");
}

function shortRange(range: string): string {
  return range.length > 24 ? `${range.slice(0, 21)}…` : range;
}

function showToast(msg: string) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    el.className = "toast";
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.classList.add("is-visible");
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el?.classList.remove("is-visible"), 3500);
}

function syncStickyOffsets() {
  const topBar = document.querySelector<HTMLElement>(".top-bar");
  const reviewBar = document.getElementById("review-bar");
  const topH = topBar ? topBar.offsetHeight : 0;
  const reviewH = reviewBar && !reviewBar.classList.contains("hidden") ? reviewBar.offsetHeight : 0;
  document.documentElement.style.setProperty("--top-bar-h", `${topH}px`);
  document.documentElement.style.setProperty("--sticky-offset", `${topH + reviewH + 8}px`);
}

let topBarObserver: ResizeObserver | null = null;
function observeTopChrome() {
  topBarObserver?.disconnect();
  const topBar = document.querySelector<HTMLElement>(".top-bar");
  const reviewBar = document.getElementById("review-bar");
  if (typeof ResizeObserver !== "undefined") {
    topBarObserver = new ResizeObserver(syncStickyOffsets);
    if (topBar) topBarObserver.observe(topBar);
    if (reviewBar) topBarObserver.observe(reviewBar);
  }
  syncStickyOffsets();
}

function clearHostContextIfAttached() {
  if (!contextAttached && !canUpdateContext) return Promise.resolve();
  contextAttached = false;
  if (!canUpdateContext) return Promise.resolve();
  contextChain = contextChain.then(async () => {
    try {
      await app.updateModelContext({ content: [] });
    } catch {
      // Best-effort clear
    }
  });
  return contextChain;
}

function persistDraftsFor(targetKey: string, snapshot: ReviewComment[]) {
  saveChain = saveChain.then(async () => {
    try {
      const res = await app.callServerTool({
        name: "save_draft_comments",
        arguments: { draftKey: targetKey, comments: snapshot },
      });
      if (res.isError) {
        showToast("Warning: failed to persist draft comments.");
      }
    } catch {
      showToast("Warning: failed to persist draft comments.");
    }
  });
  return saveChain;
}

function removeDraftsFor(targetKey: string, commentIds: string[]) {
  saveChain = saveChain.then(async () => {
    try {
      const res = await app.callServerTool({
        name: "remove_draft_comments",
        arguments: { draftKey: targetKey, commentIds },
      });
      if (res.isError) {
        showToast("Warning: failed to clear submitted drafts.");
      }
    } catch {
      showToast("Warning: failed to clear submitted drafts.");
    }
  });
  return saveChain;
}

function persistDrafts() {
  if (!session) return Promise.resolve();
  return persistDraftsFor(session.draftKey, [...comments]);
}

function renderLoading(message: string) {
  root.innerHTML = `
    <div class="empty-state">
      <div class="spinner"></div>
      <div class="muted">${esc(message)}</div>
    </div>`;
}

function renderPicker(
  errorMsg = "",
  attempted?: { repo?: string; mode?: "revset" | "endpoints"; range?: string; from?: string; to?: string }
) {
  const defaultRepo = attempted?.repo ?? session?.repo ?? lastToolArgs.repo ?? "";
  const defaultMode =
    attempted?.mode ??
    (session?.mode || (lastToolArgs.from && lastToolArgs.to ? "endpoints" : "revset"));
  const defaultRange = attempted?.range ?? (session?.mode === "revset" ? session.range : lastToolArgs.range) ?? "@-";
  const defaultFrom = attempted?.from ?? session?.from ?? lastToolArgs.from ?? "";
  const defaultTo = attempted?.to ?? session?.to ?? lastToolArgs.to ?? "";

  root.innerHTML = `
    <div class="picker-wrap">
      <div class="picker-card">
        <h2>Open a jj diff</h2>
        <p class="muted">Enter a repository path and either a jj revset or explicit <code>from</code>/<code>to</code> endpoints.</p>
        ${errorMsg ? `<div class="error-banner">${esc(errorMsg)}</div>` : ""}
        <form id="open-form" class="picker-form">
          <label>
            <span>Repository path</span>
            <input id="input-repo" type="text" value="${esc(defaultRepo)}" placeholder="~/src/fastly/Varnish" required />
          </label>
          <label>
            <span>Comparison mode</span>
            <select id="input-mode" class="filter-input">
              <option value="revset"${defaultMode === "revset" ? " selected" : ""}>Revset (jj diff -r)</option>
              <option value="endpoints"${defaultMode === "endpoints" ? " selected" : ""}>Endpoints (jj diff --from --to)</option>
            </select>
          </label>
          <label id="field-range" class="${defaultMode === "endpoints" ? "hidden" : ""}">
            <span>Revision / revset</span>
            <input id="input-range" type="text" value="${esc(defaultRange)}" placeholder="base..final or @-" />
          </label>
          <div id="field-endpoints" class="${defaultMode === "endpoints" ? "" : "hidden"}" style="display:flex;flex-direction:column;gap:8px;">
            <label>
              <span>From revision</span>
              <input id="input-from" type="text" value="${esc(defaultFrom)}" placeholder="base commit or change ID" />
            </label>
            <label>
              <span>To revision</span>
              <input id="input-to" type="text" value="${esc(defaultTo)}" placeholder="target commit or change ID" />
            </label>
          </div>
          <div class="picker-actions">
            ${session ? `<button type="button" id="btn-cancel-picker" class="btn">Cancel</button>` : ""}
            <button type="submit" class="btn btn-primary">Load diff</button>
          </div>
        </form>
      </div>
    </div>`;

  const modeSel = document.getElementById("input-mode") as HTMLSelectElement | null;
  const rangeField = document.getElementById("field-range");
  const epField = document.getElementById("field-endpoints");
  modeSel?.addEventListener("change", () => {
    const isEp = modeSel.value === "endpoints";
    rangeField?.classList.toggle("hidden", isEp);
    epField?.classList.toggle("hidden", !isEp);
  });

  document.getElementById("btn-cancel-picker")?.addEventListener("click", () => {
    if (session) renderShellAndLoadView(activeViewId);
  });

  document.getElementById("open-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const repo = (document.getElementById("input-repo") as HTMLInputElement).value.trim();
    const mode = ((document.getElementById("input-mode") as HTMLSelectElement).value === "endpoints"
      ? "endpoints"
      : "revset") as "revset" | "endpoints";
    const range = (document.getElementById("input-range") as HTMLInputElement).value.trim();
    const from = (document.getElementById("input-from") as HTMLInputElement).value.trim();
    const to = (document.getElementById("input-to") as HTMLInputElement).value.trim();

    if (!repo) return;
    if (mode === "revset" && !range) return;
    if (mode === "endpoints" && (!from || !to)) {
      renderPicker("Both `from` and `to` revisions are required for endpoint comparisons.", {
        repo,
        mode,
        range,
        from,
        to,
      });
      return;
    }

    const prevWorkspace = session && session.repo === repo ? session.workspace : undefined;
    const reqGen = ++sessionGen;
    const label = mode === "endpoints" ? `${from}..${to}` : range;
    renderLoading(`Loading ${label}...`);
    try {
      const args: Record<string, string> = { repo };
      if (mode === "endpoints") {
        args.from = from;
        args.to = to;
      } else {
        args.range = range;
      }
      if (prevWorkspace) args.workspace = prevWorkspace;
      const res = await app.callServerTool({
        name: "open_jj_diff",
        arguments: args,
      });
      if (reqGen !== sessionGen) return;
      if (res.isError) {
        const errText = res.content?.map((c: any) => c.text || "").join("\n") || "Failed to load diff";
        renderPicker(errText, { repo, mode, range, from, to });
        return;
      }
      const next = res.structuredContent as unknown as DiffSession;
      await acceptSession(next, reqGen);
    } catch (err: any) {
      if (reqGen !== sessionGen) return;
      renderPicker(String(err?.message || err), { repo, mode, range, from, to });
    }
  });
}

async function acceptSession(next: DiffSession | undefined, expectedGen?: number) {
  const gen = expectedGen ?? ++sessionGen;
  if (gen !== sessionGen) return;
  if (!next || next.empty || !next.diffId) {
    renderPicker();
    return;
  }
  await clearHostContextIfAttached();
  if (gen !== sessionGen) return;

  session = next;
  activeViewId = "all";
  viewReqGen++;
  draftGen++;
  viewCache.clear();
  viewedFiles.clear();
  comments = [];
  reviewError = "";

  // Load persisted drafts via app-only tool (keeps show_jj_diff payload small)
  try {
    const dRes = await app.callServerTool({
      name: "get_draft_comments",
      arguments: { draftKey: next.draftKey },
    });
    if (gen !== sessionGen) return;
    if (dRes.isError) {
      showToast("Warning: could not restore saved draft comments.");
    } else if (Array.isArray((dRes.structuredContent as any)?.comments)) {
      comments = [...((dRes.structuredContent as any).comments as ReviewComment[])];
    }
  } catch {
    if (gen === sessionGen) showToast("Warning: could not restore saved draft comments.");
  }
  if (gen !== sessionGen) return;
  await renderShellAndLoadView("all");
}

function renderReviewBar() {
  const bar = document.getElementById("review-bar");
  if (!bar) return;
  if (comments.length === 0 && !reviewError) {
    bar.classList.add("hidden");
    syncStickyOffsets();
    return;
  }
  bar.classList.remove("hidden");

  const attachBtn = canUpdateContext
    ? `<button type="button" id="btn-attach-ctx" class="btn"${inFlightSend ? " disabled" : ""}>${contextAttached ? "Attached to next message ✓" : "Attach to next message"}</button>`
    : "";
  const sendBtn = canMessage
    ? `<button type="button" id="btn-send-review" class="btn btn-primary"${inFlightSend ? " disabled" : ""}>${inFlightSend ? "Sending..." : `Send review (${comments.length})`}</button>`
    : "";

  bar.innerHTML = `
    <div class="review-bar-inner">
      <div class="review-left">
        <span class="review-count">${comments.length} ${comments.length === 1 ? "comment" : "comments"} drafted</span>
        ${reviewError ? `<span class="review-err">${esc(reviewError)}</span>` : ""}
      </div>
      <div class="review-actions">
        ${comments.length > 0 ? `<button type="button" id="btn-clear-comments" class="btn"${inFlightSend ? " disabled" : ""}>Clear</button>` : ""}
        ${comments.length > 0 ? attachBtn : ""}
        ${comments.length > 0 ? sendBtn : ""}
      </div>
    </div>`;

  syncStickyOffsets();

  document.getElementById("btn-clear-comments")?.addEventListener("click", async () => {
    comments = [];
    draftGen++;
    reviewError = "";
    await clearHostContextIfAttached();
    await persistDrafts();
    syncInlineComments();
    renderReviewBar();
  });

  document.getElementById("btn-attach-ctx")?.addEventListener("click", async () => {
    if (!canUpdateContext || !session || inFlightSend) return;
    const origSessionGen = sessionGen;
    const origDraftGen = draftGen;
    const origSession = session;
    const snapshot = [...comments];
    reviewError = "";
    contextChain = contextChain.then(async () => {
      if (origSessionGen !== sessionGen || origDraftGen !== draftGen) return;
      try {
        const blocks = snapshot.map((c) => {
          const revLabel = c.commitId ? `commit ${c.commitId.slice(0, 12)}` : `range ${origSession.range}`;
          return {
            type: "text" as const,
            text: `Review comment on ${c.file} (${c.side} line ${c.line}, ${revLabel}) in ${origSession.repoName}:\n${c.codePreview ? `> ${c.codePreview}\n\n` : ""}${c.body}`,
            _meta: {
              "com.google.antigravity/ui": {
                label: `${c.file.split("/").pop()}:${c.line}`,
              },
            },
          };
        });
        await app.updateModelContext({ content: blocks });
        if (origSessionGen === sessionGen && origDraftGen === draftGen) {
          contextAttached = true;
        } else {
          // Drafts or session changed while attaching; clear stale host context
          await app.updateModelContext({ content: [] }).catch(() => {});
          contextAttached = false;
        }
      } catch (err: any) {
        if (origSessionGen === sessionGen) {
          contextAttached = false;
          reviewError = `Attach failed: ${String(err?.message || err)}`;
        }
      }
      if (origSessionGen === sessionGen) renderReviewBar();
    });
    await contextChain;
  });

  document.getElementById("btn-send-review")?.addEventListener("click", async () => {
    if (!canMessage || !session || comments.length === 0 || inFlightSend) return;
    inFlightSend = true;
    reviewError = "";
    renderReviewBar();

    const origSessionGen = sessionGen;
    const origSession = session;
    const snapshot = [...comments];
    const sentIds = new Set(snapshot.map((c) => c.id));
    const formatted = snapshot
      .map((c) => {
        const revLabel = c.commitId ? `commit \`${c.commitId.slice(0, 12)}\`` : `range \`${origSession.range}\``;
        return `- **\`${c.file}\`** (${c.side} L${c.line}, ${revLabel}): ${c.body}${
          c.codePreview ? `\n  > \`${c.codePreview.trim()}\`` : ""
        }`;
      })
      .join("\n");
    const msg = `Review feedback on \`${origSession.repoName}\` (\`${origSession.range}\`):\n\n${formatted}`;

    try {
      const res = (await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: msg }],
      })) as any;
      if (res?.isError) {
        if (origSessionGen === sessionGen) {
          reviewError = "Failed to send review message; drafts preserved.";
        }
      } else {
        await removeDraftsFor(origSession.draftKey, [...sentIds]);
        if (origSessionGen === sessionGen) {
          comments = comments.filter((c) => !sentIds.has(c.id));
          draftGen++;
          await clearHostContextIfAttached();
        }
      }
    } catch (err: any) {
      if (origSessionGen === sessionGen) {
        reviewError = `Send failed: ${String(err?.message || err)}`;
      }
    } finally {
      inFlightSend = false;
      if (origSessionGen === sessionGen) {
        syncInlineComments();
      }
      renderReviewBar();
    }
  });
}

function buildCommentGroupRowHtml(group: ReviewComment[]): string {
  const items = group
    .map(
      (c) => `
      <div class="comment-card" data-comment-id="${esc(c.id)}">
        <div class="comment-meta">
          <span class="mono">${esc(c.file)}:${c.line} <span class="muted">(${c.side})</span></span>
          <button type="button" class="btn-link delete-comment" data-comment-id="${esc(c.id)}">Delete</button>
        </div>
        <div class="comment-body">${esc(c.body)}</div>
      </div>`
    )
    .join("");
  return `<tr class="comment-row"><td colspan="4">${items}</td></tr>`;
}

function syncInlineComments() {
  document.querySelectorAll("tr.comment-row").forEach((el) => el.remove());

  const activeComments = comments.filter((c) => c.viewId === activeViewId);
  // Group comments by matching DOM row in insertion order
  const byRow = new Map<Element, ReviewComment[]>();
  for (const c of activeComments) {
    const lineAttr = c.side === "old" ? "data-old" : "data-new";
    const selector = `tr.diff-line[data-file="${CSS.escape(c.file)}"][${lineAttr}="${c.line}"]`;
    const row = document.querySelector(selector);
    if (!row) continue;
    const list = byRow.get(row) || [];
    list.push(c);
    byRow.set(row, list);
  }
  for (const [row, group] of byRow.entries()) {
    row.insertAdjacentHTML("afterend", buildCommentGroupRowHtml(group));
  }
}

function openCommentComposer(targetRow: HTMLElement, file: string, side: "old" | "new", line: number) {
  document.querySelectorAll("tr.composer-row").forEach((el) => el.remove());
  const isSplit = Boolean(targetRow.closest("table.diff-split"));
  const codeCell = isSplit
    ? targetRow.querySelector(side === "old" ? "td.split-left" : "td.split-right")
    : targetRow.querySelector("td.code");
  const codePreview = (codeCell?.textContent || "").slice(0, 140);

  targetRow.insertAdjacentHTML(
    "afterend",
    `<tr class="composer-row">
      <td colspan="4">
        <div class="composer-card">
          <div class="composer-header mono">Comment on ${esc(file)}:${line} (${side})</div>
          <textarea class="composer-input" rows="3" placeholder="Write review note... (Cmd/Ctrl+Enter to save)"></textarea>
          <div class="composer-actions">
            <button type="button" class="btn composer-cancel">Cancel</button>
            <button type="button" class="btn btn-primary composer-save">Add comment</button>
          </div>
        </div>
      </td>
    </tr>`
  );

  const composerRow = targetRow.nextElementSibling as HTMLElement | null;
  const textarea = composerRow?.querySelector(".composer-input") as HTMLTextAreaElement | null;
  textarea?.focus();

  const save = async () => {
    const body = textarea?.value.trim() || "";
    composerRow?.remove();
    if (!body || !session) return;

    const currentCommit =
      activeViewId === "all"
        ? ""
        : session.commits.find((c) => `c-${c.shortCommit}` === activeViewId)?.fullCommit || "";

    const isDup = comments.some(
      (c) =>
        c.viewId === activeViewId &&
        c.file === file &&
        c.side === side &&
        c.line === line &&
        c.body === body
    );
    if (isDup) {
      showToast("Identical comment already drafted on this line.");
      return;
    }

    comments.push({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      viewId: activeViewId,
      commitId: currentCommit,
      file,
      side,
      line,
      body,
      codePreview,
    });
    draftGen++;
    reviewError = "";
    await clearHostContextIfAttached();
    await persistDrafts();
    syncInlineComments();
    renderReviewBar();
  };

  composerRow?.querySelector(".composer-cancel")?.addEventListener("click", () => composerRow.remove());
  composerRow?.querySelector(".composer-save")?.addEventListener("click", save);
  textarea?.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      save();
    } else if (e.key === "Escape") {
      composerRow?.remove();
    }
  });
}

async function openFileInPane(fileUri: string) {
  try {
    const res = (await app.request(
      {
        method: "com.google.antigravity/toggle-aux-pane",
        params: { tabType: "fileView", uri: fileUri },
      } as any,
      z.object({ isError: z.boolean().optional() }).passthrough()
    )) as any;
    if (res?.isError) {
      showToast("Could not open file in side pane on this surface.");
    }
  } catch {
    showToast("Open in side pane is unavailable on this surface.");
  }
}

function renderViewContent(view: DiffView) {
  const container = document.getElementById("view-content");
  if (!container || !session) return;

  const vAdd = view.files.reduce((s, f) => s + f.additions, 0);
  const vDel = view.files.reduce((s, f) => s + f.deletions, 0);

  const sidebarItems = view.files
    .map((f) => {
      const idx = f.path.lastIndexOf("/");
      const dir = idx >= 0 ? f.path.slice(0, idx + 1) : "";
      const name = idx >= 0 ? f.path.slice(idx + 1) : f.path;
      const vKey = `${view.viewId}:${f.path}`;
      const viewedCls = viewedFiles.has(vKey) ? " is-viewed" : "";
      return `
        <a href="#${esc(f.id)}" class="sidebar-file${viewedCls}" data-path="${esc(f.path.toLowerCase())}" data-viewed-key="${esc(vKey)}">
          <div class="sidebar-file-name">
            <span class="badge badge-${f.status.toLowerCase()}">${f.status}</span>
            <div class="truncate">
              <div class="mono file-base truncate">${esc(name)}</div>
              ${dir ? `<div class="mono file-dir truncate">${esc(dir)}</div>` : ""}
            </div>
          </div>
          <div class="mono stat-mini">
            ${f.additions ? `<span class="stat-add">+${f.additions}</span>` : ""}
            ${f.deletions ? `<span class="stat-del">-${f.deletions}</span>` : ""}
          </div>
        </a>`;
    })
    .join("");

  const commitBanner = view.commit
    ? `<div class="commit-banner">
         <div class="commit-banner-top">
           <h2>${esc(view.commit.subject)}</h2>
           <div class="mono muted commit-meta">
             <span>change <code>${esc(view.commit.changeId)}</code></span>
             <span>·</span>
             <span>commit <code>${esc(view.commit.shortCommit)}</code></span>
             <span>·</span>
             <span>${esc(view.commit.author)} (${esc(view.commit.ago)})</span>
           </div>
         </div>
         ${view.commit.body ? `<pre class="commit-body">${esc(view.commit.body)}</pre>` : ""}
       </div>`
    : `<div class="commit-banner">
         <div class="commit-list-title">Commits in range (${session.summary.commitCount}${session.commitsTruncated ? ` · showing first ${session.commits.length}` : ""})</div>
         ${
           session.commits.length === 0
             ? `<div class="muted" style="font-size:12px;">No commits matched this revision range.</div>`
             : `<ol class="commit-list">
                  ${session.commits
                    .map(
                      (c) => `<li>
                        <button type="button" class="btn-link mono jump-commit" data-view="c-${esc(c.shortCommit)}">${esc(c.changeId.slice(0, 8))}</button>
                        <span class="commit-subj truncate">${esc(c.subject)}</span>
                        <span class="muted commit-ago">${esc(c.ago)}</span>
                      </li>`
                    )
                    .join("")}
                </ol>`
         }
       </div>`;

  const isSplit = view.layout === "split";
  const cardsHtml =
    view.files.length === 0
      ? `<div class="empty-card muted">No file differences in this ${view.commit ? "commit" : "revision range"}.</div>`
      : view.files
          .map((f) => {
            const vKey = `${view.viewId}:${f.path}`;
            const isViewed = viewedFiles.has(vKey);
            const isCollapsed = f.collapsed || isViewed;
            const pathDisplay =
              f.status === "R" || f.status === "C"
                ? `${esc(f.oldPath)} <span class="muted">→</span> ${esc(f.newPath)}`
                : esc(f.path);

            const body = f.emptyReason
              ? `<div class="file-empty muted">${esc(f.emptyReason)}</div>`
              : `<div class="diff-scroll">
                   <table class="diff-table ${isSplit ? "diff-split" : "diff-unified"}">
                     ${isSplit ? `<colgroup><col class="col-ln" /><col class="col-half" /><col class="col-ln" /><col class="col-half" /></colgroup>` : ""}
                     <tbody>${f.rowsHtml}</tbody>
                   </table>
                 </div>`;

            const openBtn = f.fileUri
              ? `<button type="button" class="btn-mini open-file-btn" data-uri="${esc(f.fileUri)}" title="Open file in side pane">Open</button>`
              : "";

            return `
              <section id="${esc(f.id)}" class="file-card${isCollapsed ? " is-collapsed" : ""}" data-path="${esc(f.path.toLowerCase())}">
                <header class="file-header">
                  <button type="button" class="toggle-file">
                    <span class="chev">▾</span>
                    <span class="badge badge-${f.status.toLowerCase()}">${f.status}</span>
                    <span class="mono file-title truncate">${pathDisplay}</span>
                    ${f.collapsed ? `<span class="pill-gen">generated</span>` : ""}
                  </button>
                  <div class="file-controls">
                    <span class="mono stat-add">+${f.additions}</span>
                    <span class="mono stat-del">-${f.deletions}</span>
                    ${openBtn}
                    <label class="viewed-label">
                      <input type="checkbox" class="viewed-cb" data-viewed-key="${esc(vKey)}"${isViewed ? " checked" : ""} />
                      <span>Viewed</span>
                    </label>
                  </div>
                </header>
                <div class="file-content">${body}</div>
              </section>`;
          })
          .join("");

  container.innerHTML = `
    <div class="workspace-grid">
      <aside class="sidebar">
        <div class="sidebar-head">
          <span class="muted">${view.files.length} files</span>
          <span class="mono"><span class="stat-add">+${vAdd}</span> <span class="stat-del">-${vDel}</span></span>
        </div>
        <input type="search" id="file-filter" class="filter-input" placeholder="Filter files..." />
        <nav class="sidebar-list">${sidebarItems}</nav>
      </aside>
      <main class="diff-main">
        ${commitBanner}
        ${cardsHtml}
      </main>
    </div>`;

  container.querySelectorAll(".jump-commit").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextView = (btn as HTMLElement).dataset.view;
      if (nextView) selectView(nextView);
    });
  });

  container.querySelectorAll(".open-file-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const uri = (btn as HTMLElement).dataset.uri;
      if (uri) openFileInPane(uri);
    });
  });

  container.querySelector("#file-filter")?.addEventListener("input", (e) => {
    const q = (e.target as HTMLInputElement).value.trim().toLowerCase();
    container.querySelectorAll<HTMLElement>(".sidebar-file, .file-card").forEach((el) => {
      el.classList.toggle("hidden", q !== "" && !(el.dataset.path || "").includes(q));
    });
  });

  syncInlineComments();
}

async function selectView(viewId: string) {
  if (!session) return;
  const reqSessionGen = sessionGen;
  const reqViewGen = ++viewReqGen;
  const reqDiffId = session.diffId;
  const reqLayout = layoutMode;
  activeViewId = viewId;

  document.querySelectorAll<HTMLElement>(".view-tab").forEach((tab) => {
    tab.classList.toggle("is-active", tab.dataset.view === viewId);
  });

  const cacheKey = `${viewId}:${reqLayout}`;
  const cached = viewCache.get(cacheKey);
  if (cached) {
    renderViewContent(cached);
    return;
  }

  const container = document.getElementById("view-content");
  if (container) {
    container.innerHTML = `<div class="empty-state"><div class="spinner"></div><div class="muted">Rendering diff...</div></div>`;
  }

  try {
    const res = await app.callServerTool({
      name: "get_diff_view",
      arguments: { diffId: reqDiffId, viewId, layout: reqLayout },
    });
    if (reqSessionGen !== sessionGen || reqViewGen !== viewReqGen) return;
    if (res.isError) {
      const msg = res.content?.map((c: any) => c.text || "").join("\n") || "Failed to render view";
      if (container) container.innerHTML = `<div class="error-banner">${esc(msg)}</div>`;
      return;
    }
    const view = res.structuredContent as unknown as DiffView;
    viewCache.set(cacheKey, view);
    while (viewCache.size > MAX_CLIENT_VIEWS) {
      const oldest = viewCache.keys().next().value;
      if (oldest) viewCache.delete(oldest);
    }
    renderViewContent(view);
  } catch (err: any) {
    if (reqSessionGen !== sessionGen || reqViewGen !== viewReqGen) return;
    if (container) container.innerHTML = `<div class="error-banner">${esc(String(err?.message || err))}</div>`;
  }
}

async function renderShellAndLoadView(viewId: string) {
  if (!session) return;
  const s = session.summary;
  const tabs = [
    { id: "all", badge: `${s.fileCount}f`, label: `All changes (${s.commitCount})` },
    ...session.commits.map((c) => ({
      id: `c-${c.shortCommit}`,
      badge: c.changeId.slice(0, 8),
      label: c.subject,
    })),
  ];

  root.innerHTML = `
    <div class="top-bar">
      <div class="top-row">
        <div class="title-group">
          <span class="repo-name">${esc(session.repoName)}</span>
          <button type="button" id="btn-change-range" class="range-pill mono" title="${esc(session.range)} — click to change">${esc(shortRange(session.range))}</button>
          <span class="mono muted top-stats">${s.fileCount} files · <span class="stat-add">+${s.additions}</span> <span class="stat-del">-${s.deletions}</span></span>
        </div>
        <div class="toolbar">
          <div class="segmented" role="group" aria-label="Diff layout">
            <button type="button" id="btn-unified" class="seg-btn${layoutMode === "unified" ? " is-active" : ""}">Unified</button>
            <button type="button" id="btn-split" class="seg-btn${layoutMode === "split" ? " is-active" : ""}">Split</button>
          </div>
          <button type="button" id="btn-expand-all" class="btn">Expand</button>
          <button type="button" id="btn-collapse-all" class="btn">Collapse</button>
        </div>
      </div>
      <div class="tab-strip">
        ${tabs
          .map(
            (t) =>
              `<button type="button" class="view-tab${t.id === viewId ? " is-active" : ""}" data-view="${esc(t.id)}"><span class="mono tab-badge">${esc(t.badge)}</span><span class="truncate tab-label">${esc(t.label)}</span></button>`
          )
          .join("")}
      </div>
    </div>
    <div id="review-bar" class="review-bar hidden"></div>
    <div id="view-content" class="content-wrap"></div>`;

  const setMode = (next: "unified" | "split") => {
    if (layoutMode === next) return;
    layoutMode = next;
    document.getElementById("btn-unified")?.classList.toggle("is-active", next === "unified");
    document.getElementById("btn-split")?.classList.toggle("is-active", next === "split");
    selectView(activeViewId);
  };

  document.getElementById("btn-unified")?.addEventListener("click", () => setMode("unified"));
  document.getElementById("btn-split")?.addEventListener("click", () => setMode("split"));
  document.getElementById("btn-change-range")?.addEventListener("click", () => renderPicker());
  document.getElementById("btn-expand-all")?.addEventListener("click", () => {
    document.querySelectorAll(".file-card").forEach((c) => c.classList.remove("is-collapsed"));
  });
  document.getElementById("btn-collapse-all")?.addEventListener("click", () => {
    document.querySelectorAll(".file-card").forEach((c) => c.classList.add("is-collapsed"));
  });
  document.querySelectorAll<HTMLElement>(".view-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      if (tab.dataset.view) selectView(tab.dataset.view);
    });
  });

  observeTopChrome();
  renderReviewBar();
  await selectView(viewId);
}

// Global delegated handlers
document.addEventListener("click", async (e) => {
  const target = e.target as HTMLElement;

  const toggle = target.closest(".toggle-file");
  if (toggle) {
    toggle.closest(".file-card")?.classList.toggle("is-collapsed");
    return;
  }

  const addCmt = target.closest(".add-cmt") as HTMLElement | null;
  if (addCmt) {
    const row = addCmt.closest("tr.diff-line") as HTMLElement | null;
    if (!row) return;
    const file = row.dataset.file || "";
    const side = (addCmt.dataset.side === "old" ? "old" : "new") as "old" | "new";
    const line = Number(addCmt.dataset.line || 0);
    if (file && line > 0) {
      openCommentComposer(row, file, side, line);
    }
    return;
  }

  const delCmt = target.closest(".delete-comment") as HTMLElement | null;
  if (delCmt) {
    const cid = delCmt.dataset.commentId;
    const idx = comments.findIndex((c) => c.id === cid);
    if (idx >= 0) {
      comments.splice(idx, 1);
      draftGen++;
      reviewError = "";
      await clearHostContextIfAttached();
      await persistDrafts();
      syncInlineComments();
      renderReviewBar();
    }
  }
});

document.addEventListener("change", (e) => {
  const target = e.target as HTMLInputElement;
  if (!target.classList.contains("viewed-cb")) return;
  const vKey = target.dataset.viewedKey || "";
  if (!vKey) return;
  if (target.checked) viewedFiles.add(vKey);
  else viewedFiles.delete(vKey);
  target.closest(".file-card")?.classList.toggle("is-collapsed", target.checked);
  document.querySelectorAll<HTMLElement>(`.sidebar-file[data-viewed-key="${CSS.escape(vKey)}"]`).forEach((a) => {
    a.classList.toggle("is-viewed", target.checked);
  });
});

document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || e.isComposing) return;
  const target = e.target as HTMLElement;
  if (target.matches("input, textarea, select") || target.isContentEditable) return;
  if (e.key === "u") document.getElementById("btn-unified")?.click();
  if (e.key === "s") document.getElementById("btn-split")?.click();
});

// Register MCP App handlers BEFORE connect()
app.ontoolinput = ({ arguments: args }: any) => {
  sessionGen++;
  lastToolArgs = {
    repo: args?.repo,
    range: args?.range,
    from: args?.from,
    to: args?.to,
  };
  const range = args?.range || (args?.from && args?.to ? `${args.from}..${args.to}` : "");
  renderLoading(range ? `Loading jj diff (${range})...` : "Loading jj diff...");
};

app.ontoolresult = (result: any) => {
  if (result?.isError) {
    const msg = result.content?.map((c: any) => c.text || "").join("\n") || "Tool failed";
    renderPicker(msg);
    return;
  }
  acceptSession(result?.structuredContent as DiffSession | undefined);
};

(app as any).ontoolcancelled = () => {
  sessionGen++;
  if (session) renderShellAndLoadView(activeViewId);
  else renderPicker("Diff load was cancelled.");
};

app.onhostcontextchanged = (ctx: any) => {
  if (ctx?.theme) applyTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

renderLoading("Connecting to jj-diff...");
await app.connect();

const caps = app.getHostCapabilities() as any;
canMessage = Boolean(caps?.message);
canUpdateContext = Boolean(caps?.updateModelContext);

const ctx = app.getHostContext() as any;
if (ctx?.theme) applyTheme(ctx.theme);
if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
