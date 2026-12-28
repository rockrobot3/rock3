#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# CI 壳脚本基线门（R6-d，N-48）：入口脚本须有 SPDX、严格模式（直接 set -euo pipefail
# 或 source ci/lib/rr3-shell.sh）、禁 set -x、禁本机绝对路径；已迁移脚本禁裸 mktemp/cd。
# 存量未迁移脚本登记在 LEGACY 清单，只减不增；新脚本不在清单且无严格模式即红。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

LEGACY="$(cat "$ROOT/ci/platform/shell-lint-legacy.txt" 2>/dev/null || true)"

is_legacy() {
  printf '%s\n' "$LEGACY" | grep -qxF "$1"
}

scan_root() {
  local root="$1"
  local bad=0 legacy_n=0 f rel line
  while IFS= read -r f; do
    rel="${f#"$root"/}"
    [ "$rel" = "ci/platform/shell-lint.sh" ] && continue
    IFS= read -r line <"$f" || true
    case "$line" in
      '#!'*) ;;
      *) continue ;;
    esac
    if ! grep -q "SPDX-License-Identifier: Apache-2.0" "$f"; then
      echo "FAIL  shell-lint: $rel 缺 SPDX 头" >&2
      bad=1
    fi
    if grep -qE '^[[:space:]]*set -x' "$f"; then
      echo "FAIL  shell-lint: $rel 含 set -x（泄密/噪声）" >&2
      bad=1
    fi
    if grep -nE '/home/[A-Za-z0-9]|/Users/[A-Za-z0-9]' "$f" \
        | grep -vE "re\.compile|-e '/Users|-e '/home" | grep -q .; then
      echo "FAIL  shell-lint: $rel 含本机绝对路径" >&2
      bad=1
    fi
    if grep -q "rr3-shell.sh" "$f" && [ "$rel" != "ci/lib/rr3-shell.sh" ]; then
      if grep -qE '(^|[[:space:]])mktemp ' "$f"; then
        echo "FAIL  shell-lint: $rel 已迁移仍裸 mktemp（用 rr3_tmpfile/rr3_tmpdir）" >&2
        bad=1
      fi
      if grep -qE '^[[:space:]]*cd ' "$f"; then
        echo "FAIL  shell-lint: $rel 已迁移仍裸 cd（用 rr3_cd_root）" >&2
        bad=1
      fi
    fi
    if ! grep -qE 'set -euo pipefail|rr3-shell\.sh' "$f"; then
      if is_legacy "$rel"; then
        legacy_n=$((legacy_n + 1))
      else
        echo "FAIL  shell-lint: $rel 缺严格模式（set -euo pipefail 或 source rr3-shell.sh）" >&2
        bad=1
      fi
    fi
  done < <(find "$root/ci" -name '*.sh' -not -path '*/node_modules/*' | sort)
  if [ "$bad" -eq 0 ]; then
    echo "PASS  shell-lint: 壳脚本基线通过（遗留待迁移 $legacy_n 个，只减不增）"
  fi
  return "$bad"
}

expect_red() {
  local td="$1" body="$2" note="$3"
  printf '#!/usr/bin/env bash\n# SPDX-License-Identifier: Apache-2.0\n%b' "$body" >"$td/ci/platform/bad.sh"
  if bash "$0" --scan-root "$td" >/dev/null 2>&1; then
    echo "FAIL  shell-lint 自检：$note 未拦" >&2
    return 1
  fi
}

self_test() {
  local td bad=0
  td="$(mktemp -d "${TMPDIR:-/tmp}/rr3-shell-lint.XXXXXX")"
  trap "rm -rf '$td'" EXIT
  mkdir -p "$td/ci/platform"
  printf '#!/usr/bin/env bash\n# SPDX-License-Identifier: Apache-2.0\nset -euo pipefail\n' >"$td/ci/platform/ok.sh"
  printf '#!/usr/bin/env bash\n# SPDX-License-Identifier: Apache-2.0\necho hi\n' >"$td/ci/platform/bad.sh"
  if bash "$0" --scan-root "$td" >/dev/null 2>&1; then
    echo "FAIL  shell-lint 自检：缺严格模式未拦" >&2
    bad=1
  fi
  expect_red "$td" 'set -euo pipefail\nset -x\n' "set -x" || bad=1
  expect_red "$td" '. ci/lib/rr3-shell.sh\nmktemp /tmp/x\n' "迁移脚本裸 mktemp" || bad=1
  local leak
  leak="$(printf '/ho%s/dev/x' me)"
  expect_red "$td" "set -euo pipefail\necho $leak\n" "本机路径" || bad=1
  if [ "$bad" -eq 0 ]; then
    echo "PASS  shell-lint 自检（正例 + 4 负例）"
  fi
  return "$bad"
}

if [ "${1:-}" = "--scan-root" ]; then
  scan_root "$2"
  exit $?
fi
if [ "${1:-}" = "--self-test" ]; then
  self_test
  exit $?
fi
self_test
scan_root "$ROOT"
