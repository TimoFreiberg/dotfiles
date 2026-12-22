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

type ItemStatus = "draft" | "attached" | "sent";

interface ReviewItem {
  id: string;
  viewId: string;
  commitId: string;
  file: string;
  side: "old" | "new";
  line: number;
  startLine?: number;
  body: string; // "" for bare quote, non-empty for comment
  codePreview: string;
  status: ItemStatus;
  sentAt?: number;
}

interface PendingSelection {
  file: string;
  side: "old" | "new";
  startLine: number;
  endLine: number;
  text: string;
  endRow: HTMLElement;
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
let activeViewId = "all";
let layoutMode: "unified" | "split" = "unified";
let sidebarOpen = window.innerWidth >= 1100;
let wrapLines = true;
const viewCache = new Map<string, DiffView>();
const viewedFiles = new Set<string>(); // keyed by `${viewId}:${path}`
let items: ReviewItem[] = [];
let reviewNote = "";
let trayOpen = false;
let showSentInline = false;
let pendingSel: PendingSelection | null = null;
let canMessage = false;
let canUpdateContext = false;
let inFlightSend = false;
let reviewError = "";
let toastTimer: ReturnType<typeof setTimeout> | null = null;
let lastToolArgs: { repo?: string; range?: string; from?: string; to?: string } = {};
let saveChain: Promise<void> = Promise.resolve();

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

function formatLineSpan(startLine: number | undefined, line: number): string {
  return startLine && startLine !== line ? `L${startLine}–L${line}` : `L${line}`;
}

function formatTime(ts?: number): string {
  if (!ts) return "";
  try {
    return new Date(ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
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

function persistItemsFor(targetKey: string, snapshot: ReviewItem[]) {
  saveChain = saveChain.then(async () => {
    try {
      const res = await app.callServerTool({
        name: "save_draft_comments",
        arguments: { draftKey: targetKey, comments: snapshot },
      });
      if (res.isError) {
        showToast("Warning: failed to persist review items.");
      }
    } catch {
      showToast("Warning: failed to persist review items.");
    }
  });
  return saveChain;
}

function persistItems() {
  if (!session) return Promise.resolve();
  return persistItemsFor(session.draftKey, [...items]);
}

function markItemsStatusFor(targetKey: string, itemIds: string[], status: ItemStatus, sentAt?: number) {
  saveChain = saveChain.then(async () => {
    try {
      const res = await app.callServerTool({
        name: "mark_items_status",
        arguments: { draftKey: targetKey, itemIds, status, ...(sentAt ? { sentAt } : {}) },
      });
      if (res.isError) {
        showToast("Warning: failed to update review item status.");
      }
    } catch {
      showToast("Warning: failed to update review item status.");
    }
  });
  return saveChain;
}

function formatReviewMarkdown(
  targetSession: DiffSession,
  batch: ReviewItem[],
  note: string
): string {
  const header = `Review feedback on \`${targetSession.repoName}\` (\`${targetSession.range}\`):`;
  const formattedItems = batch
    .map((item) => {
      const span = formatLineSpan(item.startLine, item.line);
      const revLabel = item.commitId
        ? `commit \`${item.commitId.slice(0, 12)}\``
        : `range \`${targetSession.range}\``;
      const snippet = item.codePreview.trim();
      const quoteBlock = snippet
        ? `\n  \`\`\`\n${snippet
            .split("\n")
            .map((l) => `  ${l}`)
            .join("\n")}\n  \`\`\``
        : "";
      if (item.body) {
        return `- **\`${item.file}\`** (${item.side} ${span}, ${revLabel}): ${item.body}${quoteBlock}`;
      }
      return `- **\`${item.file}\`** (${item.side} ${span}, ${revLabel}) *(quoted)*:${quoteBlock}`;
    })
    .join("\n\n");

  const parts = [header];
  if (note.trim()) parts.push(note.trim());
  parts.push(formattedItems);
  return parts.join("\n\n");
}

function updateTabBadges() {
  const counts = new Map<string, number>();
  for (const item of items) {
    if (item.status !== "draft") continue;
    counts.set(item.viewId, (counts.get(item.viewId) || 0) + 1);
  }
  document.querySelectorAll<HTMLElement>(".view-tab").forEach((tab) => {
    const vid = tab.dataset.view || "";
    const count = counts.get(vid) || 0;
    let badge = tab.querySelector<HTMLElement>(".tab-draft-count");
    if (count > 0) {
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "tab-draft-count";
        tab.appendChild(badge);
      }
      badge.textContent = String(count);
    } else if (badge) {
      badge.remove();
    }
  });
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
  const defaultRange =
    attempted?.range ?? (session?.mode === "revset" ? session.range : lastToolArgs.range) ?? "@-";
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

  const prevDraftCount = items.filter((i) => i.status === "draft").length;
  const sameDraftKey = session && session.draftKey === next.draftKey;

  session = next;
  activeViewId = "all";
  viewReqGen++;
  viewCache.clear();
  viewedFiles.clear();
  hideSelectionPopover();
  reviewError = "";

  if (!sameDraftKey) {
    if (prevDraftCount > 0) {
      showToast(`Diff updated — ${prevDraftCount} unsent draft(s) kept on previous revision.`);
    }
    items = [];
    reviewNote = "";
    trayOpen = false;
    try {
      const dRes = await app.callServerTool({
        name: "get_draft_comments",
        arguments: { draftKey: next.draftKey },
      });
      if (gen !== sessionGen) return;
      if (dRes.isError) {
        showToast("Warning: could not restore saved review items.");
      } else if (Array.isArray((dRes.structuredContent as any)?.comments)) {
        items = ((dRes.structuredContent as any).comments as ReviewItem[]).map((c) => ({
          ...c,
          status: c.status || "draft",
        }));
      }
    } catch {
      if (gen === sessionGen) showToast("Warning: could not restore saved review items.");
    }
  }
  if (gen !== sessionGen) return;
  await renderShellAndLoadView("all");
}

function renderReviewBar() {
  const bar = document.getElementById("review-bar");
  if (!bar) return;

  const drafts = items.filter((i) => i.status === "draft");
  const attached = items.filter((i) => i.status === "attached");
  const sent = items.filter((i) => i.status === "sent");

  if (drafts.length === 0 && attached.length === 0 && sent.length === 0 && !reviewError) {
    bar.classList.add("hidden");
    trayOpen = false;
    updateTabBadges();
    syncStickyOffsets();
    return;
  }
  bar.classList.remove("hidden");

  const otherTabDrafts = drafts.filter((i) => i.viewId !== activeViewId).length;
  const draftLabel =
    drafts.length === 0
      ? "0 drafts"
      : `${drafts.length} ${drafts.length === 1 ? "draft" : "drafts"}${otherTabDrafts > 0 ? ` (${otherTabDrafts} in other tabs)` : ""}`;

  const primaryRow =
    drafts.length > 0 || reviewError
      ? `<div class="review-bar-inner">
           <div class="review-left">
             ${
               drafts.length > 0
                 ? `<button type="button" id="btn-toggle-tray" class="btn-pill-count">${esc(draftLabel)} ${trayOpen ? "▴" : "▾"}</button>`
                 : ""
             }
             ${
               drafts.length > 0
                 ? `<input id="review-note-input" type="text" class="review-note-input" value="${esc(reviewNote)}" placeholder="Optional framing note… (⌘↵ to send)"${inFlightSend ? " disabled" : ""} />`
                 : ""
             }
             ${reviewError ? `<span class="review-err">${esc(reviewError)}</span>` : ""}
           </div>
           <div class="review-actions">
             ${drafts.length > 0 ? `<button type="button" id="btn-clear-drafts" class="btn"${inFlightSend ? " disabled" : ""}>Clear</button>` : ""}
             ${
               drafts.length > 0 && canUpdateContext
                 ? `<button type="button" id="btn-handoff-composer" class="btn" title="Move current drafts into one pill on the main chat composer (for @-mentions or slash commands). Antigravity does not notify the diff view when you send or remove it."${inFlightSend ? " disabled" : ""}>Attach to chat</button>`
                 : ""
             }
             ${
               drafts.length > 0 && canMessage
                 ? `<button type="button" id="btn-send-review" class="btn btn-primary"${inFlightSend ? " disabled" : ""}>${inFlightSend ? "Sending…" : `Send review (${drafts.length})`}</button>`
                 : ""
             }
           </div>
         </div>`
      : "";

  const trayHtml =
    trayOpen && drafts.length > 0
      ? `<div class="draft-tray">
           ${drafts
             .map((d) => {
               const span = formatLineSpan(d.startLine, d.line);
               const preview = d.body || d.codePreview.trim().split("\n")[0] || "(quoted)";
               return `<button type="button" class="tray-item" data-item-id="${esc(d.id)}">
                 <span class="mono tray-loc">${esc(d.file.split("/").pop() || d.file)}:${span}</span>
                 <span class="tray-preview truncate">${esc(preview)}</span>
                 ${d.viewId !== activeViewId ? `<span class="tray-tab-tag mono">${esc(d.viewId)}</span>` : ""}
               </button>`;
             })
             .join("")}
         </div>`
      : "";

  const statusChips: string[] = [];
  if (attached.length > 0) {
    statusChips.push(
      `<span class="status-chip">
        <span>${attached.length} handed to chat composer (delivery unknown)</span>
        <button type="button" id="btn-restore-attached" class="btn-link">Restore</button>
        <button type="button" id="btn-dismiss-attached" class="btn-link">Dismiss</button>
      </span>`
    );
  }
  if (sent.length > 0) {
    statusChips.push(
      `<span class="status-chip">
        <span>✓ ${sent.length} sent</span>
        <button type="button" id="btn-toggle-sent" class="btn-link">${showSentInline ? "Hide inline" : "Show inline"}</button>
        <button type="button" id="btn-clear-sent" class="btn-link">Clear sent</button>
      </span>`
    );
  }
  const statusRow =
    statusChips.length > 0 ? `<div class="review-status-row">${statusChips.join("")}</div>` : "";

  bar.innerHTML = `${primaryRow}${trayHtml}${statusRow}`;
  updateTabBadges();
  syncStickyOffsets();

  const noteInput = document.getElementById("review-note-input") as HTMLInputElement | null;
  noteInput?.addEventListener("input", () => {
    reviewNote = noteInput.value;
  });
  noteInput?.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      document.getElementById("btn-send-review")?.click();
    }
  });

  document.getElementById("btn-toggle-tray")?.addEventListener("click", () => {
    trayOpen = !trayOpen;
    renderReviewBar();
  });

  bar.querySelectorAll<HTMLElement>(".tray-item").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const target = items.find((i) => i.id === btn.dataset.itemId);
      if (!target) return;
      trayOpen = false;
      renderReviewBar();
      if (target.viewId !== activeViewId) {
        await selectView(target.viewId);
      }
      const lineAttr = target.side === "old" ? "data-old" : "data-new";
      const row = document.querySelector<HTMLElement>(
        `tr.diff-line[data-file="${CSS.escape(target.file)}"][${lineAttr}="${target.line}"]`
      );
      if (row) {
        row.closest(".file-card")?.classList.remove("is-collapsed");
        row.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  });

  document.getElementById("btn-clear-drafts")?.addEventListener("click", async () => {
    items = items.filter((i) => i.status !== "draft");
    reviewNote = "";
    reviewError = "";
    trayOpen = false;
    await persistItems();
    syncInlineComments();
    renderReviewBar();
  });

  document.getElementById("btn-handoff-composer")?.addEventListener("click", async () => {
    if (!canUpdateContext || !session || drafts.length === 0 || inFlightSend) return;
    reviewError = "";
    const origSessionGen = sessionGen;
    const origSession = session;
    const batch = [...drafts];
    const batchIds = batch.map((i) => i.id);
    const md = formatReviewMarkdown(origSession, batch, reviewNote);
    try {
      await app.updateModelContext({
        content: [
          {
            type: "text",
            text: md,
            _meta: {
              "com.google.antigravity/ui": {
                label: `jj-diff review (${batch.length})`,
              },
            },
          },
        ],
      });
      await markItemsStatusFor(origSession.draftKey, batchIds, "attached");
      if (origSessionGen === sessionGen) {
        const idSet = new Set(batchIds);
        items = items.map((i) => (idSet.has(i.id) ? { ...i, status: "attached" } : i));
        reviewNote = "";
        trayOpen = false;
        showToast(`Handed ${batch.length} item(s) to the main chat composer.`);
      }
    } catch (err: any) {
      if (origSessionGen === sessionGen) {
        reviewError = `Attach failed: ${String(err?.message || err)}`;
      }
    }
    if (origSessionGen === sessionGen) {
      syncInlineComments();
    }
    renderReviewBar();
  });

  document.getElementById("btn-send-review")?.addEventListener("click", async () => {
    if (!canMessage || !session || drafts.length === 0 || inFlightSend) return;
    inFlightSend = true;
    reviewError = "";
    renderReviewBar();

    const origSessionGen = sessionGen;
    const origSession = session;
    const batch = [...drafts];
    const batchIds = batch.map((i) => i.id);
    const msg = formatReviewMarkdown(origSession, batch, reviewNote);

    try {
      const res = (await app.sendMessage({
        role: "user",
        content: [{ type: "text", text: msg }],
      })) as any;
      if (res?.isError) {
        if (origSessionGen === sessionGen) {
          reviewError = "Failed to send review; drafts preserved.";
        }
      } else {
        const now = Date.now();
        await markItemsStatusFor(origSession.draftKey, batchIds, "sent", now);
        if (origSessionGen === sessionGen) {
          const idSet = new Set(batchIds);
          items = items.map((i) => (idSet.has(i.id) ? { ...i, status: "sent", sentAt: now } : i));
          reviewNote = "";
          trayOpen = false;
          showToast(`Sent ${batch.length} review item(s) to chat.`);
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

  document.getElementById("btn-restore-attached")?.addEventListener("click", async () => {
    if (!session) return;
    const attachedIds = items.filter((i) => i.status === "attached").map((i) => i.id);
    items = items.map((i) => (i.status === "attached" ? { ...i, status: "draft" } : i));
    if (canUpdateContext) {
      await app.updateModelContext({ content: [] }).catch(() => {});
    }
    await markItemsStatusFor(session.draftKey, attachedIds, "draft");
    syncInlineComments();
    renderReviewBar();
  });

  document.getElementById("btn-dismiss-attached")?.addEventListener("click", async () => {
    items = items.filter((i) => i.status !== "attached");
    await persistItems();
    syncInlineComments();
    renderReviewBar();
  });

  document.getElementById("btn-toggle-sent")?.addEventListener("click", () => {
    showSentInline = !showSentInline;
    syncInlineComments();
    renderReviewBar();
  });

  document.getElementById("btn-clear-sent")?.addEventListener("click", async () => {
    items = items.filter((i) => i.status !== "sent");
    await persistItems();
    syncInlineComments();
    renderReviewBar();
  });
}

function buildItemGroupRowHtml(group: ReviewItem[]): string {
  const cards = group
    .map((item) => {
      const span = formatLineSpan(item.startLine, item.line);
      if (item.status === "sent") {
        const summary = item.body || item.codePreview.trim().split("\n")[0] || "(quoted)";
        return `
          <div class="comment-card is-sent" data-item-id="${esc(item.id)}">
            <div class="comment-meta">
              <span class="mono">✓ sent${item.sentAt ? ` ${esc(formatTime(item.sentAt))}` : ""} · ${esc(item.file)}:${span}</span>
              <button type="button" class="btn-link reopen-item" data-item-id="${esc(item.id)}">Reopen</button>
            </div>
            <div class="comment-body muted">${esc(summary)}</div>
          </div>`;
      }
      if (item.status === "attached") {
        const summary = item.body || item.codePreview.trim().split("\n")[0] || "(quoted)";
        return `
          <div class="comment-card is-sent" data-item-id="${esc(item.id)}">
            <div class="comment-meta">
              <span class="mono">↗ handed to composer · ${esc(item.file)}:${span}</span>
              <button type="button" class="btn-link reopen-item" data-item-id="${esc(item.id)}">Reopen</button>
            </div>
            <div class="comment-body muted">${esc(summary)}</div>
          </div>`;
      }
      const isQuoteOnly = !item.body;
      return `
        <div class="comment-card" data-item-id="${esc(item.id)}">
          <div class="comment-meta">
            <span class="mono">${isQuoteOnly ? "Quoted" : "Comment"} · ${esc(item.file)}:${span} <span class="muted">(${item.side})</span></span>
            <div class="comment-card-actions">
              <button type="button" class="btn-link edit-item" data-item-id="${esc(item.id)}">${isQuoteOnly ? "Add note" : "Edit"}</button>
              <button type="button" class="btn-link delete-item" data-item-id="${esc(item.id)}">Delete</button>
            </div>
          </div>
          ${isQuoteOnly && item.codePreview ? `<pre class="composer-quote">${esc(item.codePreview)}</pre>` : ""}
          ${item.body ? `<div class="comment-body">${esc(item.body)}</div>` : ""}
        </div>`;
    })
    .join("");
  return `<tr class="comment-row"><td colspan="4">${cards}</td></tr>`;
}

function syncInlineComments() {
  document.querySelectorAll("tr.comment-row").forEach((el) => el.remove());

  const visibleItems = items.filter((item) => {
    if (item.viewId !== activeViewId) return false;
    if (item.status === "sent" && !showSentInline) return false;
    return true;
  });

  const byRow = new Map<Element, ReviewItem[]>();
  for (const item of visibleItems) {
    const lineAttr = item.side === "old" ? "data-old" : "data-new";
    const selector = `tr.diff-line[data-file="${CSS.escape(item.file)}"][${lineAttr}="${item.line}"]`;
    const row = document.querySelector(selector);
    if (!row) continue;
    const list = byRow.get(row) || [];
    list.push(item);
    byRow.set(row, list);
  }
  for (const [row, group] of byRow.entries()) {
    row.insertAdjacentHTML("afterend", buildItemGroupRowHtml(group));
  }
}

function openItemEditor(item: ReviewItem, cardEl: HTMLElement) {
  const bodyArea = cardEl.querySelector(".comment-body") as HTMLElement | null;
  if (cardEl.querySelector(".inline-edit-wrap")) return;
  if (bodyArea) bodyArea.classList.add("hidden");

  cardEl.insertAdjacentHTML(
    "beforeend",
    `<div class="inline-edit-wrap">
       <textarea class="composer-input" rows="3" placeholder="Add or edit note… (⌘↵ to save)">${esc(item.body)}</textarea>
       <div class="composer-actions">
         <button type="button" class="btn edit-cancel">Cancel</button>
         <button type="button" class="btn btn-primary edit-save">Save</button>
       </div>
     </div>`
  );
  const wrap = cardEl.querySelector(".inline-edit-wrap") as HTMLElement;
  const ta = wrap.querySelector("textarea") as HTMLTextAreaElement;
  ta.focus();
  ta.setSelectionRange(ta.value.length, ta.value.length);

  const commit = async () => {
    item.body = ta.value.trim();
    await persistItems();
    syncInlineComments();
    renderReviewBar();
  };

  wrap.querySelector(".edit-cancel")?.addEventListener("click", () => {
    wrap.remove();
    bodyArea?.classList.remove("hidden");
  });
  wrap.querySelector(".edit-save")?.addEventListener("click", commit);
  ta.addEventListener("keydown", (e) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      commit();
    } else if (e.key === "Escape") {
      wrap.remove();
      bodyArea?.classList.remove("hidden");
    }
  });
}

function openCommentComposer(
  targetRow: HTMLElement,
  file: string,
  side: "old" | "new",
  line: number,
  startLine?: number,
  selectedPreview?: string
) {
  document.querySelectorAll("tr.composer-row").forEach((el) => el.remove());
  const isSplit = Boolean(targetRow.closest("table.diff-split"));
  const codeCell = isSplit
    ? targetRow.querySelector(side === "old" ? "td.split-left" : "td.split-right")
    : targetRow.querySelector("td.code");
  const codePreview = (selectedPreview ?? codeCell?.textContent ?? "").slice(0, 1200);
  const spanLabel = formatLineSpan(startLine, line);

  targetRow.insertAdjacentHTML(
    "afterend",
    `<tr class="composer-row">
      <td colspan="4">
        <div class="composer-card">
          <div class="composer-header mono">Comment on ${esc(file)}:${spanLabel} (${side})</div>
          ${selectedPreview ? `<pre class="composer-quote">${esc(codePreview)}</pre>` : ""}
          <textarea class="composer-input" rows="3" placeholder="Write review note… (⌘↵ to save)"></textarea>
          <div class="composer-actions">
            <button type="button" class="btn composer-cancel">Cancel</button>
            <button type="button" class="btn btn-primary composer-save">Add to review</button>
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

    const isDup = items.some(
      (c) =>
        c.status === "draft" &&
        c.viewId === activeViewId &&
        c.file === file &&
        c.side === side &&
        c.line === line &&
        c.startLine === startLine &&
        c.body === body
    );
    if (isDup) {
      showToast("Identical note already in review on this line.");
      return;
    }

    items.push({
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
      viewId: activeViewId,
      commitId: currentCommit,
      file,
      side,
      line,
      ...(startLine && startLine !== line ? { startLine } : {}),
      body,
      codePreview,
      status: "draft",
    });
    reviewError = "";
    await persistItems();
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
                   <table class="diff-table ${isSplit ? "diff-split" : "diff-unified"}${wrapLines ? " is-wrapped" : ""}">
                     ${
                       isSplit
                         ? `<colgroup><col class="col-ln" /><col class="col-half" /><col class="col-ln" /><col class="col-half" /></colgroup>`
                         : `<colgroup><col class="col-ln" /><col class="col-ln" /><col class="col-sig" /><col class="col-code" /></colgroup>`
                     }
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
      <aside class="sidebar${sidebarOpen ? "" : " hidden"}">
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
  renderReviewBar();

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
          <button type="button" id="btn-toggle-wrap" class="btn${wrapLines ? " is-toggled" : ""}" title="Toggle line wrapping (w)">Wrap</button>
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
    <button type="button" id="btn-toggle-sidebar" class="sidebar-edge-toggle" title="Toggle file list (b)" aria-label="Toggle file list" aria-expanded="${sidebarOpen ? "true" : "false"}">${sidebarOpen ? "‹" : "›"}</button>
    <div id="review-bar" class="review-bar hidden"></div>
    <div id="view-content" class="content-wrap"></div>`;

  const setMode = (next: "unified" | "split") => {
    if (layoutMode === next) return;
    layoutMode = next;
    document.getElementById("btn-unified")?.classList.toggle("is-active", next === "unified");
    document.getElementById("btn-split")?.classList.toggle("is-active", next === "split");
    selectView(activeViewId);
  };

  document.getElementById("btn-toggle-sidebar")?.addEventListener("click", () => {
    sidebarOpen = !sidebarOpen;
    const btn = document.getElementById("btn-toggle-sidebar");
    if (btn) {
      btn.textContent = sidebarOpen ? "‹" : "›";
      btn.setAttribute("aria-expanded", sidebarOpen ? "true" : "false");
    }
    document.querySelector(".sidebar")?.classList.toggle("hidden", !sidebarOpen);
  });
  document.getElementById("btn-toggle-wrap")?.addEventListener("click", () => {
    wrapLines = !wrapLines;
    document.getElementById("btn-toggle-wrap")?.classList.toggle("is-toggled", wrapLines);
    document.querySelectorAll(".diff-table").forEach((t) => t.classList.toggle("is-wrapped", wrapLines));
  });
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

// Selection popover (unified: Quote adds a body-less draft item; Comment opens inline composer)
function getSelectionPopover(): HTMLElement {
  let el = document.getElementById("sel-popover");
  if (!el) {
    el = document.createElement("div");
    el.id = "sel-popover";
    el.className = "sel-popover hidden";
    el.innerHTML = `
      <button type="button" id="sel-quote-btn" class="sel-btn">Quote</button>
      <button type="button" id="sel-comment-btn" class="sel-btn sel-btn-primary">Comment</button>`;
    document.body.appendChild(el);

    el.addEventListener("mousedown", (e) => e.preventDefault());

    el.querySelector("#sel-quote-btn")?.addEventListener("click", async () => {
      const selInfo = pendingSel;
      hideSelectionPopover();
      window.getSelection()?.removeAllRanges();
      if (!selInfo || !session) return;
      const currentCommit =
        activeViewId === "all"
          ? ""
          : session.commits.find((c) => `c-${c.shortCommit}` === activeViewId)?.fullCommit || "";
      items.push({
        id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        viewId: activeViewId,
        commitId: currentCommit,
        file: selInfo.file,
        side: selInfo.side,
        line: selInfo.endLine,
        ...(selInfo.startLine !== selInfo.endLine ? { startLine: selInfo.startLine } : {}),
        body: "",
        codePreview: selInfo.text,
        status: "draft",
      });
      reviewError = "";
      await persistItems();
      syncInlineComments();
      renderReviewBar();
      const span = formatLineSpan(selInfo.startLine, selInfo.endLine);
      showToast(`Added ${selInfo.file.split("/").pop()}:${span} quote to review`);
    });

    el.querySelector("#sel-comment-btn")?.addEventListener("click", () => {
      const selInfo = pendingSel;
      hideSelectionPopover();
      window.getSelection()?.removeAllRanges();
      if (!selInfo) return;
      openCommentComposer(
        selInfo.endRow,
        selInfo.file,
        selInfo.side,
        selInfo.endLine,
        selInfo.startLine,
        selInfo.text
      );
    });
  }
  return el;
}

function hideSelectionPopover() {
  pendingSel = null;
  document.getElementById("sel-popover")?.classList.add("hidden");
}

function closestElement(node: Node | null): HTMLElement | null {
  if (!node) return null;
  return node.nodeType === Node.ELEMENT_NODE ? (node as HTMLElement) : node.parentElement;
}

function resolveDiffSelection(): { info: PendingSelection; rect: DOMRect } | null {
  const sel = window.getSelection();
  if (!sel || sel.isCollapsed || sel.rangeCount === 0) return null;
  const text = sel.toString().trim();
  if (!text) return null;

  const range = sel.getRangeAt(0);
  const startEl = closestElement(range.startContainer);
  const endEl = closestElement(range.endContainer);
  if (!startEl || !endEl) return null;
  if (startEl.closest(".composer-card, .comment-card, input, textarea")) return null;

  const startRow = startEl.closest("tr.diff-line") as HTMLElement | null;
  const endRow = endEl.closest("tr.diff-line") as HTMLElement | null;
  if (!startRow || !endRow) return null;
  const file = startRow.dataset.file || "";
  if (!file || file !== endRow.dataset.file) return null;

  const isSplit = Boolean(startRow.closest("table.diff-split"));
  let side: "old" | "new" = "new";
  if (isSplit) {
    side = startEl.closest("td.split-left") ? "old" : "new";
  } else {
    side = startRow.dataset.new ? "new" : "old";
  }

  const lineFromRow = (row: HTMLElement, preferred: "old" | "new"): number => {
    const p = preferred === "old" ? row.dataset.old : row.dataset.new;
    const fb = preferred === "old" ? row.dataset.new : row.dataset.old;
    return Number(p || fb || 0);
  };
  const l1 = lineFromRow(startRow, side);
  const l2 = lineFromRow(endRow, side);
  if (!l1 && !l2) return null;
  const startLine = Math.min(l1 || l2, l2 || l1);
  const endLine = Math.max(l1 || l2, l2 || l1);

  const rect = range.getBoundingClientRect();
  if (rect.width === 0 && rect.height === 0) return null;

  return {
    info: {
      file,
      side,
      startLine,
      endLine,
      text: text.slice(0, 2000),
      endRow,
    },
    rect,
  };
}

function updateSelectionPopover() {
  const resolved = resolveDiffSelection();
  if (!resolved) {
    hideSelectionPopover();
    return;
  }
  pendingSel = resolved.info;
  const pop = getSelectionPopover();
  pop.classList.remove("hidden");
  const popW = pop.offsetWidth || 130;
  const popH = pop.offsetHeight || 30;
  const top = Math.max(8, resolved.rect.top - popH - 8);
  const centerX = resolved.rect.left + resolved.rect.width / 2 - popW / 2;
  const left = Math.max(8, Math.min(window.innerWidth - popW - 8, centerX));
  pop.style.top = `${top}px`;
  pop.style.left = `${left}px`;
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

  const editBtn = target.closest(".edit-item") as HTMLElement | null;
  if (editBtn) {
    const item = items.find((i) => i.id === editBtn.dataset.itemId);
    const card = editBtn.closest(".comment-card") as HTMLElement | null;
    if (item && card) openItemEditor(item, card);
    return;
  }

  const reopenBtn = target.closest(".reopen-item") as HTMLElement | null;
  if (reopenBtn) {
    const item = items.find((i) => i.id === reopenBtn.dataset.itemId);
    if (item && session) {
      item.status = "draft";
      await markItemsStatusFor(session.draftKey, [item.id], "draft");
      syncInlineComments();
      renderReviewBar();
    }
    return;
  }

  const delBtn = target.closest(".delete-item") as HTMLElement | null;
  if (delBtn) {
    const id = delBtn.dataset.itemId;
    const idx = items.findIndex((i) => i.id === id);
    if (idx >= 0) {
      items.splice(idx, 1);
      reviewError = "";
      await persistItems();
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

document.addEventListener("mouseup", () => {
  requestAnimationFrame(updateSelectionPopover);
});

document.addEventListener("keyup", (e) => {
  if (e.key === "Escape") {
    hideSelectionPopover();
    return;
  }
  if (e.shiftKey) requestAnimationFrame(updateSelectionPopover);
});

document.addEventListener("mousedown", (e) => {
  if (!(e.target as HTMLElement)?.closest("#sel-popover")) {
    hideSelectionPopover();
  }
});

window.addEventListener("scroll", hideSelectionPopover, { passive: true });

document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.repeat || e.isComposing) return;
  const target = e.target as HTMLElement;
  if (target.matches("input, textarea, select") || target.isContentEditable) return;
  if (e.key === "u") document.getElementById("btn-unified")?.click();
  if (e.key === "s") document.getElementById("btn-split")?.click();
  if (e.key === "b") document.getElementById("btn-toggle-sidebar")?.click();
  if (e.key === "w") document.getElementById("btn-toggle-wrap")?.click();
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
