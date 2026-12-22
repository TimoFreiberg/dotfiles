import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  RESOURCE_MIME_TYPE,
  registerAppResource,
  registerAppTool,
} from "@modelcontextprotocol/ext-apps/server";
import { z } from "zod";
import { loadJjDiff, renderView } from "./diff.mjs";

const __dirname = dirname(fileURLToPath(import.meta.url));
const APP_HTML_PATH = process.env.JJ_DIFF_APP_HTML || resolve(__dirname, "../dist/app.html");
const APP_URI = "ui://jj-diff/app.html";

const MAX_CACHED_DIFFS = 12;
const MAX_CACHE_BYTES = 32 * 1024 * 1024;
const MAX_INITIAL_COMMITS = 100;

const diffCache = new Map();
const draftStore = new Map(); // key: entry.draftKey -> ReviewComment[]
let lastDiffId = null;

function entryBytes(entry) {
  let bytes = entry.rawBytes || 0;
  for (const r of entry.rawCommitFiles.values()) bytes += r.bytes || 0;
  for (const v of entry.renderedViews.values()) bytes += v.bytes || 0;
  return bytes;
}

function evictCacheIfNeeded() {
  while (diffCache.size > MAX_CACHED_DIFFS) {
    const oldest = diffCache.keys().next().value;
    diffCache.delete(oldest);
  }
  let totalBytes = 0;
  for (const entry of diffCache.values()) totalBytes += entryBytes(entry);
  if (totalBytes <= MAX_CACHE_BYTES) return;

  for (const [id, entry] of diffCache.entries()) {
    if (totalBytes <= MAX_CACHE_BYTES) break;
    if (id !== lastDiffId && diffCache.size > 1) {
      totalBytes -= entryBytes(entry);
      diffCache.delete(id);
      continue;
    }
    for (const [k, v] of entry.renderedViews.entries()) {
      entry.renderedViews.delete(k);
      totalBytes -= v.bytes || 0;
      if (totalBytes <= MAX_CACHE_BYTES) break;
    }
    for (const [k, r] of entry.rawCommitFiles.entries()) {
      if (totalBytes <= MAX_CACHE_BYTES) break;
      entry.rawCommitFiles.delete(k);
      totalBytes -= r.bytes || 0;
    }
  }
}

function rememberDiff(entry) {
  const diffId = randomUUID().slice(0, 12);
  diffCache.set(diffId, entry);
  lastDiffId = diffId;
  evictCacheIfNeeded();
  return diffId;
}

/** Compact metadata for `show_jj_diff` so `CallToolResult` stays well under Antigravity's 1 MiB cap. */
function summarizeEntry(diffId, entry) {
  const truncatedCommits = entry.commits.length > MAX_INITIAL_COMMITS;
  const compactCommits = entry.commits.slice(0, MAX_INITIAL_COMMITS).map((c) => ({
    changeId: c.changeId,
    shortCommit: c.shortCommit,
    fullCommit: c.fullCommit,
    author: c.author.slice(0, 80),
    ago: c.ago.slice(0, 40),
    subject: c.subject.slice(0, 200),
  }));
  return {
    diffId,
    draftKey: entry.draftKey,
    repo: entry.repo,
    workspace: entry.workspace,
    repoName: entry.repoName,
    mode: entry.mode,
    from: entry.from,
    to: entry.to,
    range: entry.range,
    commits: compactCommits,
    commitsTruncated: truncatedCommits,
    summary: entry.summary,
  };
}

const server = new McpServer({
  name: "jj-diff",
  version: "0.1.0",
});

registerAppResource(
  server,
  "jj-diff-app",
  APP_URI,
  {
    description: "Interactive jj revision-range diff viewer",
    mimeType: RESOURCE_MIME_TYPE,
    _meta: {
      ui: {
        prefersBorder: false,
      },
    },
  },
  async () => {
    const html = readFileSync(APP_HTML_PATH, "utf8");
    return {
      contents: [
        {
          uri: APP_URI,
          mimeType: RESOURCE_MIME_TYPE,
          text: html,
        },
      ],
    };
  }
);

registerAppTool(
  server,
  "show_jj_diff",
  {
    title: "Show jj diff",
    description:
      "Open an interactive jj revision-range diff viewer in the Antigravity side pane. Pass repo path and either a jj revset (`range`) or explicit `from`/`to` endpoints. Uses --ignore-working-copy so unsnapshotted edits in @ are not auto-snapshotted.",
    inputSchema: {
      repo: z
        .string()
        .optional()
        .describe("Path to the jj repository (or workspace). Optional; defaults to last opened repo."),
      range: z
        .string()
        .optional()
        .describe("jj revset expression such as '<base>..<final>' or '@-'."),
      from: z
        .string()
        .optional()
        .describe("Optional explicit base revision for endpoint tree comparison (pair with `to`)."),
      to: z
        .string()
        .optional()
        .describe("Optional explicit target revision for endpoint tree comparison (pair with `from`)."),
      workspace: z
        .string()
        .optional()
        .describe("Optional workspace checkout path used when opening full files in the side pane."),
    },
    _meta: {
      ui: {
        resourceUri: APP_URI,
      },
      "com.google.antigravity/ui": {
        entrypoints: [
          { type: "aux_pane", title: "jj Diff" },
          { type: "global", title: "jj Diff" },
        ],
      },
    },
  },
  async ({ repo, range, from, to, workspace }) => {
    if (!repo && !range && !from && !to) {
      if (lastDiffId && diffCache.has(lastDiffId)) {
        const entry = diffCache.get(lastDiffId);
        return {
          content: [{ type: "text", text: `Opened jj diff for ${entry.repoName} (${entry.range})` }],
          structuredContent: summarizeEntry(lastDiffId, entry),
        };
      }
      return {
        content: [{ type: "text", text: "Opened jj Diff viewer (enter a repo and revision range)." }],
        structuredContent: { empty: true },
      };
    }

    const effectiveRepo = repo || (lastDiffId && diffCache.get(lastDiffId)?.repo) || process.cwd();
    const entry = await loadJjDiff({
      repo: effectiveRepo,
      range,
      from,
      to,
      workspace,
    });
    const diffId = rememberDiff(entry);
    const s = entry.summary;
    return {
      content: [
        {
          type: "text",
          text: `Opened jj diff for ${entry.repoName} (${entry.range}): ${s.commitCount} commits, ${s.fileCount} files, +${s.additions}/-${s.deletions}.`,
        },
      ],
      structuredContent: summarizeEntry(diffId, entry),
    };
  }
);

registerAppTool(
  server,
  "get_diff_view",
  {
    title: "Get rendered diff view",
    description: "App-only tool returning Shiki-highlighted HTML rows for a view and layout.",
    inputSchema: {
      diffId: z.string(),
      viewId: z.string().default("all"),
      layout: z.enum(["unified", "split"]).default("unified"),
    },
    _meta: {
      ui: {
        visibility: ["app"],
      },
    },
  },
  async ({ diffId, viewId, layout }) => {
    const entry = diffCache.get(diffId);
    if (!entry) {
      throw new Error(`Diff session expired or not found: ${diffId}`);
    }
    const view = await renderView(entry, viewId, layout);
    evictCacheIfNeeded();
    return {
      content: [{ type: "text", text: `Loaded view ${viewId} (${layout}, ${view.files.length} files)` }],
      structuredContent: view,
    };
  }
);

registerAppTool(
  server,
  "open_jj_diff",
  {
    title: "Open jj diff from UI",
    description: "App-only tool to load a new repo/range or from/to endpoints directly from the viewer header.",
    inputSchema: {
      repo: z.string(),
      range: z.string().optional(),
      from: z.string().optional(),
      to: z.string().optional(),
      workspace: z.string().optional(),
    },
    _meta: {
      ui: {
        visibility: ["app"],
      },
    },
  },
  async ({ repo, range, from, to, workspace }) => {
    const entry = await loadJjDiff({ repo, range, from, to, workspace });
    const diffId = rememberDiff(entry);
    return {
      content: [{ type: "text", text: `Loaded ${entry.repoName} (${entry.range})` }],
      structuredContent: summarizeEntry(diffId, entry),
    };
  }
);

const ReviewItemSchema = z.object({
  id: z.string(),
  viewId: z.string(),
  commitId: z.string(),
  file: z.string(),
  side: z.enum(["old", "new"]),
  line: z.number(),
  startLine: z.number().optional(),
  body: z.string(),
  codePreview: z.string(),
  status: z.enum(["draft", "attached", "sent"]).default("draft"),
  sentAt: z.number().optional(),
});

registerAppTool(
  server,
  "get_draft_comments",
  {
    title: "Get review items",
    description: "App-only tool that fetches persisted review items for a resolved diff key.",
    inputSchema: {
      draftKey: z.string(),
    },
    _meta: {
      ui: {
        visibility: ["app"],
      },
    },
  },
  async ({ draftKey }) => {
    const comments = draftStore.get(draftKey) || [];
    return {
      content: [{ type: "text", text: `Loaded ${comments.length} review item(s)` }],
      structuredContent: { draftKey, comments },
    };
  }
);

const MAX_DRAFT_KEYS = 50;

registerAppTool(
  server,
  "save_draft_comments",
  {
    title: "Save review items",
    description: "App-only tool that persists review items in server memory keyed by resolved revisions.",
    inputSchema: {
      draftKey: z.string(),
      comments: z.array(ReviewItemSchema),
    },
    _meta: {
      ui: {
        visibility: ["app"],
      },
    },
  },
  async ({ draftKey, comments }) => {
    if (comments.length === 0) {
      draftStore.delete(draftKey);
    } else {
      draftStore.set(draftKey, comments);
      while (draftStore.size > MAX_DRAFT_KEYS) {
        const oldest = draftStore.keys().next().value;
        draftStore.delete(oldest);
      }
    }
    return {
      content: [{ type: "text", text: `Saved ${comments.length} review item(s)` }],
      structuredContent: { count: comments.length },
    };
  }
);

registerAppTool(
  server,
  "mark_items_status",
  {
    title: "Update status of specific review items",
    description: "App-only tool that atomically transitions specific item IDs (e.g. draft -> sent or attached) without clobbering newer drafts.",
    inputSchema: {
      draftKey: z.string(),
      itemIds: z.array(z.string()),
      status: z.enum(["draft", "attached", "sent"]),
      sentAt: z.number().optional(),
    },
    _meta: {
      ui: {
        visibility: ["app"],
      },
    },
  },
  async ({ draftKey, itemIds, status, sentAt }) => {
    const idSet = new Set(itemIds);
    const existing = draftStore.get(draftKey) || [];
    let updated = 0;
    const next = existing.map((item) => {
      if (!idSet.has(item.id)) return item;
      updated++;
      return { ...item, status, ...(sentAt ? { sentAt } : {}) };
    });
    if (next.length === 0) draftStore.delete(draftKey);
    else draftStore.set(draftKey, next);
    return {
      content: [{ type: "text", text: `Marked ${updated} item(s) as ${status}` }],
      structuredContent: { updated, total: next.length },
    };
  }
);

const transport = new StdioServerTransport();
await server.connect(transport);
