import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, realpathSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, extname, relative, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { createHighlighter } from "shiki";

const JJ_TIMEOUT_MS = 30_000;
const JJ_MAX_STDOUT_BYTES = 64 * 1024 * 1024;
const MAX_DIAG_CHARS = 2000;
const COMMIT_ID_RE = /^[0-9a-f]{8,64}$/;

let highlighterPromise = null;
const loadedLangs = new Set();

async function getHighlighterForLangs(langs) {
  if (!highlighterPromise) {
    highlighterPromise = createHighlighter({
      themes: ["github-light-default", "github-dark-default"],
      langs: [...langs],
    });
    for (const l of langs) loadedLangs.add(l);
    return highlighterPromise;
  }
  const hl = await highlighterPromise;
  const missing = [...langs].filter((l) => !loadedLangs.has(l));
  if (missing.length > 0) {
    await hl.loadLanguage(...missing);
    for (const l of missing) loadedLangs.add(l);
  }
  return hl;
}

export function expandHome(p) {
  if (!p) return p;
  if (p === "~") return homedir();
  if (p.startsWith("~/")) return resolve(homedir(), p.slice(2));
  return resolve(p);
}

function truncateDiag(text) {
  const trimmed = (text || "").trim();
  if (trimmed.length <= MAX_DIAG_CHARS) return trimmed;
  return `${trimmed.slice(0, MAX_DIAG_CHARS)}… (truncated)`;
}

/** Run jj asynchronously with timeout, bounded buffers, and --color=never. */
export function runJj(repo, jjArgs) {
  return new Promise((resolvePromise, rejectPromise) => {
    const child = spawn(
      "jj",
      ["--no-pager", "--color=never", "--ignore-working-copy", "-R", repo, ...jjArgs],
      { stdio: ["ignore", "pipe", "pipe"] }
    );

    const stdoutChunks = [];
    const stderrChunks = [];
    let stdoutBytes = 0;
    let stderrBytes = 0;
    let settled = false;
    let overflowed = false;

    const finish = (err, out) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (err) rejectPromise(err);
      else resolvePromise(out);
    };

    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      finish(new Error(`jj ${jjArgs[0] || ""} timed out after ${JJ_TIMEOUT_MS / 1000}s`));
    }, JJ_TIMEOUT_MS);

    child.stdout.on("data", (chunk) => {
      stdoutBytes += chunk.length;
      if (stdoutBytes > JJ_MAX_STDOUT_BYTES) {
        overflowed = true;
        child.kill("SIGKILL");
        return;
      }
      stdoutChunks.push(chunk);
    });

    child.stderr.on("data", (chunk) => {
      if (stderrBytes < 64 * 1024) {
        stderrChunks.push(chunk);
        stderrBytes += chunk.length;
      }
    });

    child.on("error", (err) => {
      finish(new Error(`Failed to execute jj: ${err.message}`));
    });

    child.on("close", (code, signal) => {
      if (overflowed) {
        finish(new Error(`jj diff output exceeded ${JJ_MAX_STDOUT_BYTES / (1024 * 1024)} MiB limit`));
        return;
      }
      if (signal) {
        finish(new Error(`jj terminated by signal ${signal}`));
        return;
      }
      const stderrText = Buffer.concat(stderrChunks).toString("utf8");
      if (code !== 0) {
        const detail = truncateDiag(stderrText) || `exit status ${code}`;
        finish(new Error(`jj ${jjArgs[0] || ""} failed: ${detail}`));
        return;
      }
      finish(null, Buffer.concat(stdoutChunks).toString("utf8"));
    });
  });
}

export function escapeHtml(s) {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/** Decode a Git C-quoted path (e.g. "\"dir/file with \\303\\251.txt\"") into UTF-8. */
export function unquoteGitPath(raw) {
  if (!raw.startsWith('"') || !raw.endsWith('"')) return raw;
  const inner = raw.slice(1, -1);
  const chars = [...inner];
  const bytes = [];
  for (let i = 0; i < chars.length; i++) {
    if (chars[i] === "\\" && i + 1 < chars.length) {
      const next = chars[i + 1];
      if (next >= "0" && next <= "7") {
        const oct = chars.slice(i + 1, i + 4).join("");
        if (/^[0-7]{3}$/.test(oct)) {
          bytes.push(parseInt(oct, 8));
          i += 3;
          continue;
        }
      }
      const map = { a: 7, b: 8, f: 12, n: 10, r: 13, t: 9, v: 11, "\\": 92, '"': 34 };
      if (next in map) {
        bytes.push(map[next]);
        i += 1;
        continue;
      }
    }
    const buf = Buffer.from(chars[i], "utf8");
    for (const b of buf) bytes.push(b);
  }
  return Buffer.from(bytes).toString("utf8");
}

function stripDiffPrefix(rawPath) {
  const unquoted = unquoteGitPath(rawPath);
  if (unquoted === "/dev/null") return "";
  if (unquoted.startsWith("a/") || unquoted.startsWith("b/")) return unquoted.slice(2);
  return unquoted;
}

/** Parse the two paths on a `diff --git <old> <new>` header, handling Git quoting. */
function parseDiffGitHeader(line) {
  const rest = line.slice("diff --git ".length);
  const tokens = [];
  let i = 0;
  while (i < rest.length && tokens.length < 2) {
    while (i < rest.length && rest[i] === " ") i++;
    if (i >= rest.length) break;
    if (rest[i] === '"') {
      let j = i + 1;
      while (j < rest.length) {
        if (rest[j] === "\\" && j + 1 < rest.length) j += 2;
        else if (rest[j] === '"') {
          j++;
          break;
        } else j++;
      }
      tokens.push(rest.slice(i, j));
      i = j;
    } else {
      // Unquoted token: if the second token starts with ` b/` or ` "b/`, split there
      if (tokens.length === 0) {
        const quotedSecond = rest.indexOf(' "b/', i);
        const plainSecond = rest.indexOf(" b/", i);
        const splitAt =
          quotedSecond >= 0 && (plainSecond < 0 || quotedSecond < plainSecond)
            ? quotedSecond
            : plainSecond;
        if (splitAt > i) {
          tokens.push(rest.slice(i, splitAt));
          i = splitAt + 1;
        } else {
          tokens.push(rest.slice(i));
          break;
        }
      } else {
        tokens.push(rest.slice(i));
        break;
      }
    }
  }
  const oldPath = tokens[0] ? stripDiffPrefix(tokens[0]) : "";
  const newPath = tokens[1] ? stripDiffPrefix(tokens[1]) : "";
  return { oldPath, newPath };
}

const EXT_LANG = {
  ".rs": "rust",
  ".c": "c",
  ".h": "c",
  ".cc": "cpp",
  ".cpp": "cpp",
  ".hpp": "cpp",
  ".py": "python",
  ".js": "javascript",
  ".mjs": "javascript",
  ".cjs": "javascript",
  ".ts": "typescript",
  ".tsx": "tsx",
  ".jsx": "jsx",
  ".json": "json",
  ".toml": "toml",
  ".yaml": "yaml",
  ".yml": "yaml",
  ".md": "markdown",
  ".sh": "bash",
  ".bash": "bash",
  ".zsh": "bash",
  ".nix": "nix",
  ".go": "go",
  ".java": "java",
  ".rb": "ruby",
  ".css": "css",
  ".html": "html",
  ".xml": "xml",
  ".sql": "sql",
  ".bzl": "python",
  ".star": "python",
  ".vtc": "bash",
  ".vcl": "c",
};

function detectLang(filePath) {
  const base = basename(filePath);
  if (base === "BUCK" || base === "BUILD" || base === "BUILD.bazel") return "python";
  if (base === "Makefile" || base === "justfile") return "makefile";
  if (base === "Dockerfile") return "dockerfile";
  if (base === "Cargo.lock") return "toml";
  return EXT_LANG[extname(base).toLowerCase()] || "text";
}

function isGeneratedFile(filePath) {
  const base = basename(filePath);
  if (
    base === "Cargo.lock" ||
    base === "package-lock.json" ||
    base === "pnpm-lock.yaml" ||
    base === "yarn.lock" ||
    base === "flake.lock" ||
    base === "bun.lock" ||
    base === "bun.lockb"
  ) {
    return true;
  }
  return filePath.startsWith("vendor/") && base === "BUCK";
}

export function parseGitDiff(diffText) {
  const files = [];
  const lines = diffText.split("\n");
  let current = null;
  let currentHunk = null;
  let oldLine = 0;
  let newLine = 0;

  const finalizeFile = (f) => {
    if (!f) return;
    f.path = f.status === "D" ? f.oldPath || f.newPath || f.path : f.newPath || f.oldPath || f.path;
    if (f.path) files.push(f);
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith("diff --git ")) {
      finalizeFile(current);
      const { oldPath, newPath } = parseDiffGitHeader(line);
      current = {
        oldPath,
        newPath,
        path: newPath || oldPath,
        status: "M",
        modeChanged: false,
        additions: 0,
        deletions: 0,
        isBinary: false,
        hunks: [],
      };
      currentHunk = null;
      continue;
    }
    if (!current) continue;

    if (!currentHunk) {
      if (line.startsWith("new file mode")) {
        current.status = "A";
      } else if (line.startsWith("deleted file mode")) {
        current.status = "D";
        current.path = current.oldPath || current.path;
      } else if (line.startsWith("old mode ") || line.startsWith("new mode ")) {
        current.modeChanged = true;
      } else if (line.startsWith("rename from ")) {
        current.status = "R";
        current.oldPath = unquoteGitPath(line.slice("rename from ".length));
      } else if (line.startsWith("rename to ")) {
        current.newPath = unquoteGitPath(line.slice("rename to ".length));
        current.path = current.newPath;
      } else if (line.startsWith("copy from ")) {
        current.status = "C";
        current.oldPath = unquoteGitPath(line.slice("copy from ".length));
      } else if (line.startsWith("copy to ")) {
        current.newPath = unquoteGitPath(line.slice("copy to ".length));
        current.path = current.newPath;
      } else if (line.startsWith("--- ")) {
        const p = stripDiffPrefix(line.slice(4).split("\t")[0]);
        if (p) current.oldPath = p;
      } else if (line.startsWith("+++ ")) {
        const p = stripDiffPrefix(line.slice(4).split("\t")[0]);
        if (p) {
          current.newPath = p;
          current.path = p;
        }
      } else if (line.startsWith("Binary files ") || line === "GIT binary patch") {
        current.isBinary = true;
      } else if (line.startsWith("@@ ")) {
        const hm = line.match(/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$/);
        if (hm) {
          oldLine = Number(hm[1]);
          newLine = Number(hm[3]);
          currentHunk = { header: line, lines: [] };
          current.hunks.push(currentHunk);
        }
      }
    } else {
      if (line.startsWith("@@ ")) {
        const hm = line.match(/^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$/);
        if (hm) {
          oldLine = Number(hm[1]);
          newLine = Number(hm[3]);
          currentHunk = { header: line, lines: [] };
          current.hunks.push(currentHunk);
        }
      } else if (line.startsWith("+")) {
        currentHunk.lines.push({ type: "add", oldNum: null, newNum: newLine++, text: line.slice(1) });
        current.additions++;
      } else if (line.startsWith("-")) {
        currentHunk.lines.push({ type: "del", oldNum: oldLine++, newNum: null, text: line.slice(1) });
        current.deletions++;
      } else if (line.startsWith(" ")) {
        currentHunk.lines.push({ type: "ctx", oldNum: oldLine++, newNum: newLine++, text: line.slice(1) });
      }
    }
  }
  finalizeFile(current);
  return files;
}

function computeInlineDiffRanges(oldStr, newStr) {
  if (oldStr === newStr) return { oldRanges: [], newRanges: [] };
  let pre = 0;
  const minLen = Math.min(oldStr.length, newStr.length);
  while (pre < minLen && oldStr[pre] === newStr[pre]) pre++;
  let oldEnd = oldStr.length;
  let newEnd = newStr.length;
  while (oldEnd > pre && newEnd > pre && oldStr[oldEnd - 1] === newStr[newEnd - 1]) {
    oldEnd--;
    newEnd--;
  }
  const oldChanged = oldEnd - pre;
  const newChanged = newEnd - pre;
  if (
    oldStr.length > 0 &&
    newStr.length > 0 &&
    oldChanged / oldStr.length > 0.85 &&
    newChanged / newStr.length > 0.85
  ) {
    return { oldRanges: [], newRanges: [] };
  }
  return {
    oldRanges: oldEnd > pre ? [[pre, oldEnd]] : [],
    newRanges: newEnd > pre ? [[pre, newEnd]] : [],
  };
}

function pairHunkLines(lines) {
  const rows = [];
  let i = 0;
  while (i < lines.length) {
    if (lines[i].type === "ctx") {
      rows.push({ kind: "ctx", old: lines[i], new: lines[i], oldRanges: [], newRanges: [] });
      i++;
      continue;
    }
    const dels = [];
    const adds = [];
    while (i < lines.length && lines[i].type === "del") dels.push(lines[i++]);
    while (i < lines.length && lines[i].type === "add") adds.push(lines[i++]);
    const count = Math.max(dels.length, adds.length);
    for (let k = 0; k < count; k++) {
      const d = dels[k] || null;
      const a = adds[k] || null;
      let oldRanges = [];
      let newRanges = [];
      if (d && a) {
        const r = computeInlineDiffRanges(d.text, a.text);
        oldRanges = r.oldRanges;
        newRanges = r.newRanges;
      }
      rows.push({ kind: "chg", old: d, new: a, oldRanges, newRanges });
    }
  }
  return rows;
}

function renderHighlightedLine(tokens, ranges, highlightClass) {
  if (!tokens || tokens.length === 0) return "";
  if (!ranges || ranges.length === 0) {
    return tokens
      .map((t) => {
        const content = escapeHtml(t.content);
        if (t.htmlStyle) {
          const style = Object.entries(t.htmlStyle)
            .map(([k, v]) => `${k}:${v}`)
            .join(";");
          return `<span class="tok" style="${style}">${content}</span>`;
        }
        return content;
      })
      .join("");
  }

  let offset = 0;
  const out = [];
  for (const t of tokens) {
    const tStart = offset;
    const tEnd = offset + t.content.length;
    offset = tEnd;
    const style = t.htmlStyle
      ? Object.entries(t.htmlStyle)
          .map(([k, v]) => `${k}:${v}`)
          .join(";")
      : "";

    let cursor = tStart;
    for (const [rStart, rEnd] of ranges) {
      if (rEnd <= cursor || rStart >= tEnd) continue;
      if (rStart > cursor) {
        const part = escapeHtml(t.content.slice(cursor - tStart, rStart - tStart));
        out.push(style ? `<span class="tok" style="${style}">${part}</span>` : part);
      }
      const hiStart = Math.max(cursor, rStart);
      const hiEnd = Math.min(tEnd, rEnd);
      const hiPart = escapeHtml(t.content.slice(hiStart - tStart, hiEnd - tStart));
      out.push(
        style
          ? `<mark class="${highlightClass}"><span class="tok" style="${style}">${hiPart}</span></mark>`
          : `<mark class="${highlightClass}">${hiPart}</mark>`
      );
      cursor = hiEnd;
    }
    if (cursor < tEnd) {
      const rest = escapeHtml(t.content.slice(cursor - tStart));
      out.push(style ? `<span class="tok" style="${style}">${rest}</span>` : rest);
    }
  }
  return out.join("");
}

function tokenizeLines(highlighter, lang, textLines) {
  if (textLines.length === 0) return [];
  const loaded = highlighter.getLoadedLanguages();
  const useLang = loaded.includes(lang) ? lang : "text";
  const { tokens } = highlighter.codeToTokens(textLines.join("\n"), {
    lang: useLang,
    themes: {
      light: "github-light-default",
      dark: "github-dark-default",
    },
    defaultColor: false,
  });
  return tokens;
}

function safeWorkspaceFileUri(workspaceRoot, relPath, status) {
  if (status === "D" || !relPath) return null;
  try {
    const realRoot = realpathSync(workspaceRoot);
    const full = resolve(realRoot, relPath);
    if (!existsSync(full)) return null;
    const realFull = realpathSync(full);
    const rel = relative(realRoot, realFull);
    if (rel === "" || rel.startsWith("..") || rel.startsWith("/")) return null;
    if (!statSync(realFull).isFile()) return null;
    return pathToFileURL(realFull).href;
  } catch {
    return null;
  }
}

async function resolveCommitId(repoPath, rev, opArg = []) {
  const out = (
    await runJj(repoPath, [
      ...opArg,
      "log",
      "--no-graph",
      `--revisions=${rev}`,
      "-T",
      'commit_id ++ "\\n"',
    ])
  ).trim();
  const id = out.split("\n")[0]?.trim() || "";
  if (!COMMIT_ID_RE.test(id)) {
    throw new Error(`Could not resolve revision: ${rev}`);
  }
  return id;
}

/**
 * Load a jj diff session. Uses `--ignore-working-copy` and pins all queries to
 * a single `--at-operation` snapshot so log, endpoint resolution, and diff
 * cannot diverge under concurrent jj operations.
 */
export async function loadJjDiff({ repo, range, from, to, workspace }) {
  const hasFrom = Boolean(from && from.trim());
  const hasTo = Boolean(to && to.trim());
  const hasRange = Boolean(range && range.trim());
  if (hasFrom !== hasTo) {
    throw new Error("Both `from` and `to` must be provided together for endpoint comparisons.");
  }
  if (hasFrom && hasRange) {
    throw new Error("Provide either `range` (revset) or `from`/`to` (endpoints), not both.");
  }

  const repoPath = expandHome(repo);
  const openBase = expandHome(workspace || repoPath);
  const repoName = basename(repoPath.replace(/\/+$/, ""));

  const opId = (
    await runJj(repoPath, ["op", "log", "--limit", "1", "--no-graph", "-T", 'id ++ "\\n"'])
  ).trim();
  const opArg = opId ? [`--at-operation=${opId}`] : [];

  const mode = hasFrom ? "endpoints" : "revset";
  const revset = mode === "endpoints" ? `(${from.trim()})..(${to.trim()})` : (range || "@-").trim();
  const displayRange = mode === "endpoints" ? `${from.trim()}..${to.trim()}` : revset;

  // Use jj's native json() template for unambiguous framing (one JSON object per line)
  const template =
    'json(change_id.short()) ++ "\\t" ++ json(commit_id.short()) ++ "\\t" ++ json(commit_id) ++ "\\t" ++ json(author.name()) ++ "\\t" ++ json(committer.timestamp().ago()) ++ "\\t" ++ json(description) ++ "\\n"';

  const logRaw = await runJj(repoPath, [
    ...opArg,
    "log",
    "--no-graph",
    "--reversed",
    `--revisions=${revset}`,
    "-T",
    template,
  ]);

  const commits = [];
  for (const rawLine of logRaw.split("\n")) {
    if (!rawLine.trim()) continue;
    const cols = rawLine.split("\t");
    if (cols.length < 6) continue;
    const changeId = JSON.parse(cols[0]);
    const shortCommit = JSON.parse(cols[1]);
    const fullCommit = JSON.parse(cols[2]);
    const author = JSON.parse(cols[3]);
    const ago = JSON.parse(cols[4]);
    const description = String(JSON.parse(cols.slice(5).join("\t")) || "").trim();
    if (!COMMIT_ID_RE.test(fullCommit)) continue;
    const [subject, ...bodyLines] = description.split("\n");
    commits.push({
      changeId,
      shortCommit,
      fullCommit,
      author,
      ago,
      subject: subject || "(no description)",
      body: bodyLines.join("\n").trim(),
    });
  }

  let resolvedKey;
  if (mode === "endpoints") {
    const [fromId, toId] = await Promise.all([
      resolveCommitId(repoPath, from.trim(), opArg),
      resolveCommitId(repoPath, to.trim(), opArg),
    ]);
    resolvedKey = `endpoints:${repoPath}:${fromId}..${toId}`;
  } else {
    const hash = createHash("sha256")
      .update(commits.map((c) => c.fullCommit).join(","))
      .digest("hex")
      .slice(0, 16);
    resolvedKey = `revset:${repoPath}:${hash}`;
  }

  const diffArgs =
    mode === "endpoints"
      ? [...opArg, "diff", "--git", `--from=${from.trim()}`, `--to=${to.trim()}`]
      : [...opArg, "diff", "--git", `--revisions=${revset}`];
  const combinedDiff = await runJj(repoPath, diffArgs);

  const allFiles = parseGitDiff(combinedDiff);
  const totalAdd = allFiles.reduce((s, f) => s + f.additions, 0);
  const totalDel = allFiles.reduce((s, f) => s + f.deletions, 0);

  return {
    repo: repoPath,
    workspace: openBase,
    repoName,
    mode,
    from: mode === "endpoints" ? from.trim() : undefined,
    to: mode === "endpoints" ? to.trim() : undefined,
    range: displayRange,
    draftKey: resolvedKey,
    rawBytes: Buffer.byteLength(combinedDiff, "utf8"),
    commits,
    summary: {
      commitCount: commits.length,
      fileCount: allFiles.length,
      additions: totalAdd,
      deletions: totalDel,
    },
    allFiles,
    rawCommitFiles: new Map(),
    renderedViews: new Map(),
  };
}

/** Render a single view (`all` or `c-<shortCommit>`) for the requested layout (`unified` | `split`). */
export async function renderView(entry, viewId, layout = "unified") {
  const mode = layout === "split" ? "split" : "unified";
  const cacheKey = `${viewId}:${mode}`;
  if (entry.renderedViews.has(cacheKey)) {
    return entry.renderedViews.get(cacheKey).result;
  }

  let files;
  let commit = null;
  if (viewId === "all") {
    files = entry.allFiles;
  } else {
    const shortId = viewId.replace(/^c-/, "");
    commit = entry.commits.find((c) => c.shortCommit === shortId) || null;
    if (!commit) {
      throw new Error(`Unknown viewId: ${viewId}`);
    }
    if (entry.rawCommitFiles.has(commit.fullCommit)) {
      files = entry.rawCommitFiles.get(commit.fullCommit).files;
    } else {
      const diffText = await runJj(entry.repo, ["diff", "--git", `--revisions=${commit.fullCommit}`]);
      files = parseGitDiff(diffText);
      entry.rawCommitFiles.set(commit.fullCommit, {
        files,
        bytes: Buffer.byteLength(diffText, "utf8"),
      });
    }
  }

  const neededLangs = new Set();
  for (const f of files) {
    const l = detectLang(f.path);
    if (l !== "text") neededLangs.add(l);
  }
  const highlighter = await getHighlighterForLangs(neededLangs);

  const renderedFiles = files.map((file, idx) => {
    const lang = detectLang(file.path);
    const collapsed = isGeneratedFile(file.path);
    const id = `${viewId}-f${idx}`;
    const fileUri = safeWorkspaceFileUri(entry.workspace, file.path, file.status);

    let emptyReason = "";
    if (file.isBinary) emptyReason = "Binary file changed";
    else if (file.hunks.length === 0) {
      if (file.status === "R") emptyReason = "File renamed without content changes";
      else if (file.status === "C") emptyReason = "File copied without content changes";
      else if (file.modeChanged) emptyReason = "File mode changed";
      else emptyReason = "Empty file change";
    }

    if (emptyReason) {
      return {
        id,
        path: file.path,
        oldPath: file.oldPath,
        newPath: file.newPath,
        fileUri,
        status: file.status,
        additions: file.additions,
        deletions: file.deletions,
        collapsed,
        emptyReason,
        rowsHtml: "",
      };
    }

    const rows = [];
    const fEsc = escapeHtml(file.path);

    for (const hunk of file.hunks) {
      const pairs = pairHunkLines(hunk.lines);
      const oldTexts = [];
      const newTexts = [];
      for (const r of pairs) {
        if (r.old) oldTexts.push(r.old.text);
        if (r.new && r.kind !== "ctx") newTexts.push(r.new.text);
      }
      const oldTokens = tokenizeLines(highlighter, lang, oldTexts);
      const newTokens = tokenizeLines(highlighter, lang, newTexts);
      let oi = 0;
      let ni = 0;

      const hunkHeaderEsc = escapeHtml(hunk.header);
      if (mode === "unified") {
        rows.push(
          `<tr class="hunk-row"><td class="ln"></td><td class="ln"></td><td class="sig"></td><td class="code hunk-code">${hunkHeaderEsc}</td></tr>`
        );
      } else {
        rows.push(
          `<tr class="hunk-row"><td class="ln"></td><td class="code hunk-code" colspan="3">${hunkHeaderEsc}</td></tr>`
        );
      }

      for (const r of pairs) {
        if (r.kind === "ctx") {
          const tok = oldTokens[oi++] || [];
          const html = renderHighlightedLine(tok, [], "");
          const o = r.old.oldNum;
          const n = r.old.newNum;
          if (mode === "unified") {
            rows.push(
              `<tr class="diff-ctx diff-line" data-file="${fEsc}" data-old="${o}" data-new="${n}"><td class="ln">${o}</td><td class="ln">${n}<button type="button" class="add-cmt" data-side="new" data-line="${n}" title="Comment on line ${n}">+</button></td><td class="sig"> </td><td class="code">${html}</td></tr>`
            );
          } else {
            rows.push(
              `<tr class="diff-ctx diff-line" data-file="${fEsc}" data-old="${o}" data-new="${n}"><td class="ln">${o}<button type="button" class="add-cmt" data-side="old" data-line="${o}" title="Comment on old line ${o}">+</button></td><td class="code split-left">${html}</td><td class="ln">${n}<button type="button" class="add-cmt" data-side="new" data-line="${n}" title="Comment on line ${n}">+</button></td><td class="code split-right">${html}</td></tr>`
            );
          }
        } else {
          const dTok = r.old ? oldTokens[oi++] || [] : null;
          const aTok = r.new ? newTokens[ni++] || [] : null;
          const dHtml = r.old ? renderHighlightedLine(dTok, r.oldRanges, "hl-del") : "";
          const aHtml = r.new ? renderHighlightedLine(aTok, r.newRanges, "hl-add") : "";

          if (mode === "unified") {
            if (r.old) {
              const o = r.old.oldNum;
              rows.push(
                `<tr class="diff-del diff-line" data-file="${fEsc}" data-old="${o}"><td class="ln">${o}<button type="button" class="add-cmt" data-side="old" data-line="${o}" title="Comment on old line ${o}">+</button></td><td class="ln"></td><td class="sig">-</td><td class="code">${dHtml}</td></tr>`
              );
            }
            if (r.new) {
              const n = r.new.newNum;
              rows.push(
                `<tr class="diff-add diff-line" data-file="${fEsc}" data-new="${n}"><td class="ln"></td><td class="ln">${n}<button type="button" class="add-cmt" data-side="new" data-line="${n}" title="Comment on line ${n}">+</button></td><td class="sig">+</td><td class="code">${aHtml}</td></tr>`
              );
            }
          } else {
            const leftCls = r.old ? "diff-del" : "diff-empty";
            const rightCls = r.new ? "diff-add" : "diff-empty";
            const oAttr = r.old ? ` data-old="${r.old.oldNum}"` : "";
            const nAttr = r.new ? ` data-new="${r.new.newNum}"` : "";
            rows.push(
              `<tr class="diff-line" data-file="${fEsc}"${oAttr}${nAttr}>` +
                `<td class="ln ${leftCls}">${r.old ? `${r.old.oldNum}<button type="button" class="add-cmt" data-side="old" data-line="${r.old.oldNum}" title="Comment on old line ${r.old.oldNum}">+</button>` : ""}</td>` +
                `<td class="code split-left ${leftCls}">${dHtml}</td>` +
                `<td class="ln ${rightCls}">${r.new ? `${r.new.newNum}<button type="button" class="add-cmt" data-side="new" data-line="${r.new.newNum}" title="Comment on line ${r.new.newNum}">+</button>` : ""}</td>` +
                `<td class="code split-right ${rightCls}">${aHtml}</td>` +
                `</tr>`
            );
          }
        }
      }
    }

    return {
      id,
      path: file.path,
      oldPath: file.oldPath,
      newPath: file.newPath,
      fileUri,
      status: file.status,
      additions: file.additions,
      deletions: file.deletions,
      collapsed,
      emptyReason: "",
      rowsHtml: rows.join("\n"),
    };
  });

  const viewResult = {
    viewId,
    layout: mode,
    commit,
    files: renderedFiles,
  };
  const byteSize = renderedFiles.reduce((s, f) => s + Buffer.byteLength(f.rowsHtml, "utf8"), 0);
  entry.renderedViews.set(cacheKey, { result: viewResult, bytes: byteSize });
  return viewResult;
}
