import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, "..");

const built = await Bun.build({
  entrypoints: [resolve(__dirname, "app.ts")],
  bundle: true,
  minify: true,
  target: "browser",
  format: "esm",
});

if (!built.success) {
  for (const log of built.logs) console.error(log);
  process.exit(1);
}

// Escape any literal </script sequences so inline embedding cannot terminate the tag early.
const rawJs = await built.outputs[0].text();
const js = rawJs.replace(/<\/script/gi, "<\\/script");

const css = `
:root {
  --bg: var(--color-background-primary, #111317);
  --bg-sec: var(--color-background-secondary, #171a20);
  --bg-ter: var(--color-background-tertiary, #1f242d);
  --fg: var(--color-text-primary, #e6edf3);
  --fg-muted: var(--color-text-secondary, #8b949e);
  --border: var(--color-border-primary, #2b313c);
  --border-sub: var(--color-border-secondary, #232831);
  --accent: var(--color-text-info, #58a6ff);
  --ok: var(--color-text-success, #3fb950);
  --err: var(--color-text-danger, #f85149);
  --warn: var(--color-text-warning, #d29922);
  --font: var(--font-sans, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif);
  --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --top-bar-h: 76px;
  --sticky-offset: 80px;
  --scroll-offset: 160px;
  --sidebar-w: 220px;
}

html.light {
  --bg: var(--color-background-primary, #ffffff);
  --bg-sec: var(--color-background-secondary, #f6f8fa);
  --bg-ter: var(--color-background-tertiary, #eef2f6);
  --fg: var(--color-text-primary, #1f2328);
  --fg-muted: var(--color-text-secondary, #656d76);
  --border: var(--color-border-primary, #d0d7de);
  --border-sub: var(--color-border-secondary, #e5e9ef);
  --accent: var(--color-text-info, #0969da);
  --ok: var(--color-text-success, #1a7f37);
  --err: var(--color-text-danger, #cf222e);
  --warn: var(--color-text-warning, #9a6700);
}

* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  width: 100%;
  max-width: 100%;
  overflow-x: clip;
  background: var(--bg);
  color: var(--fg);
  font-family: var(--font);
  font-size: 13px;
  line-height: 1.45;
  -webkit-font-smoothing: antialiased;
}

.hidden { display: none !important; }
.mono { font-family: var(--mono); }
.muted { color: var(--fg-muted); }
.truncate { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.tok { color: var(--shiki-dark); }
html.light .tok { color: var(--shiki-light); }

.top-bar {
  position: sticky;
  top: 0;
  z-index: 30;
  background: color-mix(in srgb, var(--bg) 94%, transparent);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--border);
  padding: 8px 14px 6px;
}
.top-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.title-group {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.repo-name {
  font-weight: 600;
  font-size: 14px;
}
.range-pill {
  background: var(--bg-sec);
  border: 1px solid var(--border);
  color: var(--fg-muted);
  border-radius: 6px;
  padding: 2px 8px;
  font-size: 12px;
  cursor: pointer;
}
.range-pill:hover { color: var(--fg); border-color: var(--accent); }
.top-stats { font-size: 12px; }

.toolbar {
  display: flex;
  align-items: center;
  gap: 6px;
}
.segmented {
  display: inline-flex;
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 2px;
}
.seg-btn {
  border: none;
  background: transparent;
  color: var(--fg-muted);
  font-size: 12px;
  font-weight: 500;
  padding: 3px 9px;
  border-radius: 4px;
  cursor: pointer;
}
.seg-btn.is-active {
  background: var(--accent);
  color: #fff;
}

.btn {
  background: var(--bg-sec);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 10px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}
.btn:hover:not(:disabled) { background: var(--bg-ter); }
.btn.is-toggled {
  background: color-mix(in srgb, var(--accent) 16%, var(--bg-sec));
  border-color: color-mix(in srgb, var(--accent) 50%, var(--border));
  color: var(--fg);
}
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.btn-primary {
  background: var(--accent);
  color: #fff;
  border-color: transparent;
}
.btn-primary:hover:not(:disabled) { filter: brightness(1.08); }
.btn-mini {
  background: transparent;
  color: var(--fg-muted);
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 1px 6px;
  font-size: 11px;
  cursor: pointer;
}
.btn-mini:hover { color: var(--fg); background: var(--bg-ter); }
.btn-link {
  background: none;
  border: none;
  padding: 0;
  color: var(--accent);
  cursor: pointer;
  font-size: 12px;
}
.btn-link:hover { text-decoration: underline; }

.tab-strip {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 8px;
  overflow-x: auto;
  padding-bottom: 2px;
}
.view-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  max-width: 280px;
  background: transparent;
  color: var(--fg-muted);
  border: 1px solid transparent;
  border-radius: 6px;
  padding: 4px 9px;
  font-size: 12px;
  cursor: pointer;
}
.view-tab:hover { background: var(--bg-ter); color: var(--fg); }
.view-tab.is-active {
  background: var(--bg-sec);
  color: var(--fg);
  border-color: var(--border);
}
.tab-badge { font-size: 11px; opacity: 0.75; }
.tab-label { max-width: 210px; }

.review-bar {
  position: sticky;
  top: var(--top-bar-h);
  z-index: 25;
  background: color-mix(in srgb, var(--accent) 12%, var(--bg));
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 35%, var(--border));
  padding: 6px 14px;
}
.review-bar-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.review-left { display: flex; align-items: center; gap: 10px; }
.review-count { font-weight: 600; font-size: 12px; }
.review-err { color: var(--err); font-size: 12px; }
.review-actions { display: flex; align-items: center; gap: 6px; }

.content-wrap {
  padding: 12px 14px 32px 18px;
}
.workspace-grid {
  display: flex;
  flex-direction: row;
  gap: 12px;
  align-items: flex-start;
}

.sidebar {
  width: var(--sidebar-w);
  min-width: 120px;
  flex-shrink: 0;
  position: sticky;
  top: calc(var(--sticky-offset) + 8px);
  max-height: calc(100vh - var(--sticky-offset) - 20px);
  z-index: 22;
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.sidebar-inner {
  flex: 1;
  min-height: 0;
  padding: 8px 10px 8px 8px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow-y: auto;
  overflow-x: hidden;
  container-type: inline-size;
}
@container (max-width: 155px) {
  .sidebar-file .stat-mini { display: none; }
}
.sidebar-resizer {
  position: absolute;
  top: 0;
  right: 0;
  bottom: 0;
  width: 6px;
  cursor: col-resize;
  touch-action: none;
  border-radius: 0 8px 8px 0;
  transition: background 0.12s;
}
.sidebar-resizer:hover,
.sidebar-resizer.is-dragging {
  background: color-mix(in srgb, var(--accent) 45%, transparent);
}
.sidebar-head {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  padding: 0 4px;
}
.filter-input {
  width: 100%;
  background: var(--bg);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 5px 8px;
  font-size: 12px;
  outline: none;
}
.filter-input:focus { border-color: var(--accent); }
.sidebar-list { display: flex; flex-direction: column; gap: 2px; }
.sidebar-file {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 6px;
  border-radius: 6px;
  text-decoration: none;
  color: var(--fg);
  font-size: 12px;
}
.sidebar-file:hover { background: var(--bg-ter); }
.sidebar-file.is-viewed { opacity: 0.45; text-decoration: line-through; }
.sidebar-file-name { display: flex; align-items: center; gap: 6px; min-width: 0; }
.file-base { font-weight: 500; }
.file-dir { font-size: 11px; color: var(--fg-muted); }
.stat-mini { display: flex; gap: 4px; font-size: 11px; flex-shrink: 0; }
.stat-add { color: var(--ok); }
.stat-del { color: var(--err); }

.diff-main {
  flex: 1;
  min-width: 0;
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.commit-banner, .empty-card {
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
}
.commit-banner-top {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.commit-banner h2 { margin: 0; font-size: 14px; }
.commit-meta { display: flex; gap: 6px; font-size: 12px; }
.commit-body {
  margin: 8px 0 0;
  font-family: var(--font);
  font-size: 12px;
  color: var(--fg-muted);
  white-space: pre-wrap;
}
.commit-list-title {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--fg-muted);
  margin-bottom: 6px;
}
.commit-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.commit-list li {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12px;
}
.commit-ago { margin-left: auto; flex-shrink: 0; font-size: 11px; }

.badge {
  display: inline-block;
  font-family: var(--mono);
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 4px;
  flex-shrink: 0;
}
.badge-a { background: color-mix(in srgb, var(--ok) 18%, transparent); color: var(--ok); }
.badge-d { background: color-mix(in srgb, var(--err) 18%, transparent); color: var(--err); }
.badge-m { background: color-mix(in srgb, var(--accent) 18%, transparent); color: var(--accent); }
.badge-r, .badge-c { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); }

.file-card {
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  scroll-margin-top: var(--scroll-offset);
}
.file-card.is-collapsed .file-content { display: none; }
.file-card.is-collapsed .chev { transform: rotate(-90deg); }

.file-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 6px 10px;
  background: var(--bg-ter);
  border-bottom: 1px solid var(--border);
  font-size: 12px;
}
.toggle-file {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
  background: none;
  border: none;
  padding: 0;
  color: var(--fg);
  cursor: pointer;
  text-align: left;
}
.chev { display: inline-block; width: 12px; color: var(--fg-muted); transition: transform 0.12s; }
.file-title { font-weight: 500; font-size: 12px; }
.pill-gen {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
  background: var(--bg-sec);
  color: var(--fg-muted);
  border: 1px solid var(--border);
  flex-shrink: 0;
}
.file-controls {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  font-size: 12px;
}
.viewed-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--fg-muted);
  cursor: pointer;
  user-select: none;
}

.file-empty { padding: 12px; font-style: italic; font-size: 12px; }
.diff-scroll { width: 100%; max-width: 100%; overflow-x: auto; background: var(--bg); }
.diff-table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--mono);
  font-size: 12px;
  line-height: 1.5;
  table-layout: fixed;
}
.col-ln { width: 44px; }
.col-sig { width: 18px; }
.col-code { width: auto; }
.col-half { width: 50%; }
.diff-table td { padding: 0; vertical-align: top; }
.diff-table td.ln {
  position: relative;
  width: 44px;
  min-width: 44px;
  padding: 0 6px 0 4px;
  text-align: right;
  color: var(--fg-muted);
  opacity: 0.7;
  user-select: none;
  border-right: 1px solid var(--border-sub);
}
.diff-table td.sig {
  width: 18px;
  min-width: 18px;
  text-align: center;
  user-select: none;
  color: var(--fg-muted);
}
.diff-table td.code {
  padding: 0 10px 0 8px;
  white-space: pre;
  tab-size: 4;
}
.diff-table.is-wrapped td.code {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.diff-table:not(.is-wrapped) {
  table-layout: auto;
}
.diff-table td.split-left {
  border-right: 1px solid var(--border);
}
.diff-table tr.diff-add, .diff-table td.diff-add {
  background: color-mix(in srgb, var(--ok) 11%, transparent);
}
.diff-table tr.diff-add td.sig { color: var(--ok); font-weight: 700; }
.diff-table tr.diff-add td.ln:first-child { box-shadow: inset 2px 0 0 var(--ok); }

.diff-table tr.diff-del, .diff-table td.diff-del {
  background: color-mix(in srgb, var(--err) 11%, transparent);
}
.diff-table tr.diff-del td.sig { color: var(--err); font-weight: 700; }
.diff-table tr.diff-del td.ln:first-child { box-shadow: inset 2px 0 0 var(--err); }

.diff-table td.diff-empty {
  background: color-mix(in srgb, var(--fg-muted) 5%, transparent);
}
.diff-table tr.hunk-row {
  background: color-mix(in srgb, var(--accent) 8%, transparent);
  border-top: 1px solid var(--border-sub);
  border-bottom: 1px solid var(--border-sub);
}
.diff-table td.hunk-code {
  color: var(--fg-muted);
  padding: 3px 10px;
  font-size: 11px;
}
mark.hl-add {
  background: color-mix(in srgb, var(--ok) 28%, transparent);
  color: inherit;
  border-radius: 2px;
}
mark.hl-del {
  background: color-mix(in srgb, var(--err) 28%, transparent);
  color: inherit;
  border-radius: 2px;
}

.add-cmt {
  display: none;
  position: absolute;
  left: 3px;
  top: 1px;
  width: 16px;
  height: 16px;
  line-height: 14px;
  text-align: center;
  border: none;
  border-radius: 3px;
  background: var(--accent);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
  padding: 0;
}
tr.diff-line:hover .add-cmt { display: inline-block; }

.composer-card, .comment-card {
  margin: 6px 12px;
  padding: 8px 10px;
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-left: 3px solid var(--accent);
  border-radius: 6px;
  font-family: var(--font);
}
.composer-header, .comment-meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 11px;
  color: var(--fg-muted);
  margin-bottom: 6px;
}
.composer-input {
  width: 100%;
  background: var(--bg);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 6px 8px;
  font-family: var(--font);
  font-size: 12px;
  resize: vertical;
  outline: none;
}
.composer-input:focus { border-color: var(--accent); }
.composer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 6px;
  margin-top: 6px;
}
.comment-body {
  font-size: 12px;
  white-space: pre-wrap;
  color: var(--fg);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 48px 16px;
}
.spinner {
  width: 22px;
  height: 22px;
  border: 2px solid var(--border);
  border-top-color: var(--accent);
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}
@keyframes spin { to { transform: rotate(360deg); } }

.picker-wrap {
  display: flex;
  justify-content: center;
  padding: 36px 16px;
}
.picker-card {
  width: 100%;
  max-width: 480px;
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 18px;
}
.picker-card h2 { margin: 0 0 6px; font-size: 16px; }
.picker-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 14px;
}
.picker-form label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
}
.picker-form input {
  background: var(--bg);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 7px 10px;
  font-family: var(--mono);
  font-size: 12px;
}
.picker-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.error-banner {
  background: color-mix(in srgb, var(--err) 14%, transparent);
  border: 1px solid color-mix(in srgb, var(--err) 40%, transparent);
  color: var(--err);
  border-radius: 6px;
  padding: 8px 10px;
  font-size: 12px;
  margin-top: 8px;
  white-space: pre-wrap;
}

.toast {
  position: fixed;
  bottom: 16px;
  right: 16px;
  z-index: 50;
  background: var(--bg-ter);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 8px 12px;
  font-size: 12px;
  opacity: 0;
  pointer-events: none;
  transform: translateY(6px);
  transition: opacity 0.15s, transform 0.15s;
}
.toast.is-visible {
  opacity: 1;
  transform: translateY(0);
}

.sel-popover {
  position: fixed;
  z-index: 60;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  background: var(--bg-sec);
  border: 1px solid var(--border);
  border-radius: 8px;
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
}
.sel-btn {
  border: none;
  background: transparent;
  color: var(--fg);
  font-family: var(--font);
  font-size: 12px;
  font-weight: 500;
  padding: 4px 10px;
  border-radius: 5px;
  cursor: pointer;
}
.sel-btn:hover { background: var(--bg-ter); }
.sel-btn-primary {
  background: var(--accent);
  color: #fff;
}
.sel-btn-primary:hover { filter: brightness(1.08); background: var(--accent); }

.composer-quote {
  margin: 0 0 6px;
  padding: 5px 8px;
  background: var(--bg);
  border: 1px solid var(--border-sub);
  border-radius: 5px;
  font-family: var(--mono);
  font-size: 11px;
  color: var(--fg-muted);
  max-height: 96px;
  overflow: auto;
  white-space: pre-wrap;
}

.review-left { flex: 1; min-width: 200px; flex-wrap: wrap; }
.btn-pill-count {
  background: var(--bg-sec);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 3px 10px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.btn-pill-count:hover { background: var(--bg-ter); }

.review-note-input {
  flex: 1;
  min-width: 180px;
  background: var(--bg);
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 4px 8px;
  font-family: var(--font);
  font-size: 12px;
  outline: none;
}
.review-note-input:focus { border-color: var(--accent); }

.draft-tray {
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid var(--border-sub);
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 180px;
  overflow-y: auto;
}
.tray-item {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  background: var(--bg-sec);
  color: var(--fg);
  border: 1px solid var(--border-sub);
  border-radius: 5px;
  padding: 4px 8px;
  font-size: 12px;
  text-align: left;
  cursor: pointer;
}
.tray-item:hover { background: var(--bg-ter); border-color: var(--border); }
.tray-loc { color: var(--accent); font-weight: 500; flex-shrink: 0; }
.tray-preview { color: var(--fg-muted); flex: 1; min-width: 0; }
.tray-tab-tag {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--bg-ter);
  color: var(--fg-muted);
  flex-shrink: 0;
}

.review-status-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 4px;
  font-size: 11px;
  color: var(--fg-muted);
}
.status-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.tab-draft-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--accent);
  color: #fff;
  font-size: 10px;
  font-weight: 700;
}

.comment-card.is-sent {
  opacity: 0.65;
  border-left-color: var(--fg-muted);
}
.is-flash {
  animation: comment-flash 1.1s ease-out;
}
@keyframes comment-flash {
  0% {
    background: color-mix(in srgb, var(--accent) 32%, var(--bg-sec));
    box-shadow: 0 0 0 2px var(--accent);
  }
  100% {
    box-shadow: 0 0 0 0 transparent;
  }
}
.comment-card-actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}
.inline-edit-wrap { margin-top: 6px; }

.sidebar-edge-toggle {
  position: fixed;
  left: 0;
  top: 50%;
  transform: translateY(-50%);
  z-index: 40;
  width: 12px;
  height: 40px;
  padding: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--bg-sec);
  color: var(--fg-muted);
  border: 1px solid var(--border);
  border-left: none;
  border-radius: 0 6px 6px 0;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
  opacity: 0.78;
  box-shadow: 2px 0 6px rgba(0, 0, 0, 0.16);
  transition: opacity 0.12s, background 0.12s, color 0.12s, width 0.12s;
}
.sidebar-edge-toggle.is-open {
  left: calc(var(--sidebar-w) + 18px);
  opacity: 1;
}
.sidebar-edge-toggle:hover {
  opacity: 1;
  width: 16px;
  background: var(--bg-ter);
  color: var(--fg);
}

.path-hover-ghost {
  position: fixed;
  z-index: 65;
  pointer-events: none;
  overflow: hidden;
  white-space: nowrap;
  /* Guarantee alpha=1 even when host --color-background-tertiary is semi-transparent */
  background-color: #171a20;
  background-image:
    linear-gradient(var(--bg-ter), var(--bg-ter)),
    linear-gradient(var(--bg), var(--bg));
  color: var(--fg);
  border: 1px solid var(--border);
  border-radius: 6px;
  box-shadow: 4px 4px 16px rgba(0, 0, 0, 0.32);
}
html.light .path-hover-ghost {
  background-color: #f6f8fa;
}
.path-hover-ghost.is-sidebar-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 5px 8px 5px 6px;
  font-size: 12px;
}
.path-hover-ghost.is-sidebar-row .sidebar-file-name {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: max-content;
}
.path-hover-ghost.is-wrapping {
  white-space: normal;
  overflow-wrap: anywhere;
}
.path-hover-ghost.is-viewed > * {
  opacity: 0.45;
  text-decoration: line-through;
}
.path-hover-ghost.is-file-title {
  display: inline-flex;
  align-items: center;
  padding: 1px 8px 1px 4px;
  font-size: 12px;
  font-weight: 500;
}
`;

const html = `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>jj Diff</title>
  <style>${css}</style>
</head>
<body>
  <div id="app"></div>
  <script type="module">${js}</script>
</body>
</html>
`;

const outDir = resolve(root, "dist");
mkdirSync(outDir, { recursive: true });
const outFile = resolve(outDir, "app.html");
writeFileSync(outFile, html, "utf8");
console.log(`Built ${outFile} (${(Buffer.byteLength(html) / 1024).toFixed(1)} KiB)`);
