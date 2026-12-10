#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: polytoken-review.sh --cwd DIR [--model MODEL] [--max-turns N] [--prompt-file PATH]

Run a non-interactive read-only review via `polytoken exec` and print the final
markdown output to stdout. Reads the prompt from --prompt-file or stdin.

Options:
  --cwd DIR           Working directory for polytoken (required)
  --model MODEL       Model or model group (default: $POLYTOKEN_REVIEW_MODEL or mg:review_thorough)
  --max-turns N       Maximum tool turns (default: 500)
  --prompt-file PATH  Read prompt from PATH (use '-' or omit to read stdin)
  -h, --help          Show this help
EOF
}

cwd=
model="${POLYTOKEN_REVIEW_MODEL:-mg:review_thorough}"
max_turns=500
prompt_file=

while (($#)); do
  case "$1" in
    -h|--help)
      usage
      exit 0
      ;;
    --cwd|--model|--max-turns|--prompt-file)
      option=$1
      if (($# < 2)) || [[ -z $2 ]]; then
        printf 'Missing value for %s\n' "$option" >&2
        exit 2
      fi
      case "$option" in
        --cwd) cwd=$2 ;;
        --model) model=$2 ;;
        --max-turns) max_turns=$2 ;;
        --prompt-file) prompt_file=$2 ;;
      esac
      shift 2
      ;;
    *)
      printf 'Unknown option: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ -z $cwd ]]; then
  printf 'Missing required option: --cwd\n' >&2
  usage >&2
  exit 2
fi

if [[ ! -d $cwd ]]; then
  printf 'Working directory does not exist: %s\n' "$cwd" >&2
  exit 2
fi

if [[ ! $max_turns =~ ^[1-9][0-9]*$ ]]; then
  printf 'Invalid --max-turns (expected positive integer): %s\n' "$max_turns" >&2
  exit 2
fi

if ! command -v polytoken >/dev/null 2>&1; then
  printf 'polytoken not found in PATH\n' >&2
  exit 127
fi

local_env="${XDG_CONFIG_HOME:-$HOME/.config}/shell/local-env.sh"
if [[ -r $local_env ]]; then
  # shellcheck source=/dev/null
  source "$local_env"
fi

tmpdir=$(mktemp -d "${TMPDIR:-/tmp}/polytoken-review.XXXXXX")
trap 'rm -rf "$tmpdir"' EXIT

input_file="$tmpdir/prompt.txt"
stdout_file="$tmpdir/stdout.txt"
stderr_file="$tmpdir/stderr.txt"

if [[ -z $prompt_file || $prompt_file == "-" ]]; then
  cat >"$input_file"
else
  if [[ ! -r $prompt_file ]]; then
    printf 'Prompt file is not readable: %s\n' "$prompt_file" >&2
    exit 2
  fi
  cp "$prompt_file" "$input_file"
fi

if ! grep -q '[^[:space:]]' "$input_file"; then
  printf 'A nonempty prompt is required (via --prompt-file or stdin).\n' >&2
  exit 2
fi

status=0
polytoken --working-dir "$cwd" exec \
  --model "$model" \
  --max-tool-turns "$max_turns" \
  <"$input_file" >"$stdout_file" 2>"$stderr_file" || status=$?

if ((status != 0)); then
  if [[ -s $stderr_file ]]; then
    cat "$stderr_file" >&2
  fi
  if [[ -s $stdout_file ]]; then
    cat "$stdout_file" >&2
  fi
  exit "$status"
fi

if ! grep -q '[^[:space:]]' "$stdout_file"; then
  printf 'polytoken exec succeeded but produced empty output.\n' >&2
  if [[ -s $stderr_file ]]; then
    cat "$stderr_file" >&2
  fi
  exit 1
fi

cat "$stdout_file"
