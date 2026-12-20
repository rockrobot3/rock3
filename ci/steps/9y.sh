# SPDX-License-Identifier: Apache-2.0
# ⑨-y 跨平台可编面：Windows 红 crate 基线 + ESP 专用工程协议头字段漂移。
# 由 check.sh 在启动段 source；函数只读写 check.sh 的全局 fail/root。
# Windows 基线与 ESP 协议头两项各成一函数（gy_windows / gy_header），
# 临时件与 fail 汇总留在 rr3_step_9y。

# Windows 红 crate 基线：target 未装即 fail-closed；装了就跑 cross check 取红 crate 数。
gy_windows() {
  if rustup target list --installed 2>/dev/null | grep -q '^x86_64-pc-windows-msvc$'; then
    gy_rc=0
    cargo check --locked --manifest-path rock3-base/runtime/Cargo.toml \
      --target x86_64-pc-windows-msvc --keep-going >"$gy_log" 2>&1 || gy_rc=$?
    gy_red=0
    if [ "$gy_rc" -ne 0 ]; then
      gy_red="$(grep -oE 'could not compile `[a-z0-9_-]+`' "$gy_log" | sort -u | wc -l | tr -d ' ')"
      if [ "$gy_red" -eq 0 ]; then
        printf 'FAIL  ⑨-y Windows cargo check 非零退出（rc=%s）但输出无 "could not compile" 归因（工具链/网络/配置级失败，非已知红 crate）——fail-closed，不放行\n' "$gy_rc"
        tail -5 "$gy_log"
        gate_y_fail=1
        return
      fi
    fi
    gy_b="$(grep -vE '^[[:space:]]*(#|$)' ci/baseline/gate-win-baseline.txt 2>/dev/null | sed -n '1p' | tr -d '[:space:]')"
    case "$gy_b" in
      ''|*[!0-9]*)
        printf 'FAIL  ⑨-y 基线文件形状坏: ci/baseline/gate-win-baseline.txt（首个非注释行须为纯整数，实得"%s"）——fail-closed，不放行\n' "${gy_b:-<缺文件或空>}"
        gate_y_fail=1
        ;;
      *)
        if [ "$gy_red" -gt "$gy_b" ]; then
          printf 'FAIL  ⑨-y Windows 红 crate 回涨: %s > 基线 %s（"只降不升"被破——新红 crate 必有一笔未归因，先归因再动基线；红名单见上 cargo 输出）\n' \
            "$gy_red" "$gy_b"
          grep -oE 'could not compile `[a-z0-9_-]+`' "$gy_log" | sort -u | sed 's/^/      红 crate: /'
          gate_y_fail=1
        elif [ "$gy_red" -lt "$gy_b" ]; then
          printf 'PASS  ⑨-y Windows 红 crate %s < 基线 %s（**红账下降 %s：须同批下调 ci/baseline/gate-win-baseline.txt**；转绿终点 = 基-33 拆修全落 count=0）\n' \
            "$gy_red" "$gy_b" "$((gy_b - gy_red))"
        else
          printf 'PASS  ⑨-y Windows 红 crate %s = 基线 %s（只降不升在账；基-33 转绿终点已至（批N19 结案），本门自此防回涨）\n' \
            "$gy_red" "$gy_b"
        fi
        ;;
    esac
  else
    printf 'FAIL  ⑨-y Windows target 未安装（rustup target add x86_64-pc-windows-msvc）——fail-closed 不设 SKIP（能跑的机器越少，漂移越没人发现）\n'
    gate_y_fail=1
  fi
}

# —— ⑨-y 附加判据：ESP 专用工程不进门禁 ④/⑥，宿主编译看不见协议头字段漂移
#    （0.0.8 静态审计实锤：payload_crc32 进场后 esp32-uart-echo 的 Rr3Header
#    字面量未跟，xtensa 固件 E0063 编不过）。S23-3 起改结构解析：先剥注释/字符串
#    （复用 metrics_scan.strip_code），逐构造点配对花括号并检查字面量体内确有
#    payload_crc32 字段（或 .. 更新语法），不再按行计数（注释/串里的字段名不再假绿）。
gy_header_parse() { # <文件…>：结构解析 Rr3Header 字面量，缺字段或解析失败即红
  python3 - "$@" <<'PY'
import re, sys
from pathlib import Path
sys.path.insert(0, "ci/audit")
from metrics_scan import strip_code

def lits(src):
    src = strip_code(src)
    out = []
    for m in re.finditer(r"\bRr3Header\s*\{", src):
        pre = src[:m.start()].rstrip()
        if re.search(r"->\s*(?:[A-Za-z_][A-Za-z0-9_]*::)*\s*$", pre) \
                or re.search(r"\b(?:struct|enum|impl|for)\s*$", pre):
            continue
        k, d = m.end() - 1, 0
        while k < len(src):
            d += (src[k] == "{") - (src[k] == "}")
            if d == 0:
                break
            k += 1
        if d:
            return None
        out.append(src[m.end():k])
    return out

bad = 0
for rel in sys.argv[1:]:
    try:
        src = Path(rel).read_text(encoding="utf-8")
    except OSError as e:
        print(f"FAIL  ⑨-y 协议头解析读取失败 {rel}: {e}")
        bad += 1
        continue
    got = lits(src)
    if got is None:
        print(f"FAIL  ⑨-y 协议头结构解析失败（花括号不配对）: {rel}")
        bad += 1
    elif any("payload_crc32" not in b and ".." not in b for b in got):
        print(f"FAIL  ⑨-y 协议头字段漂移 {rel}：{len(got)} 处构造缺 payload_crc32（缺字段即 xtensa 编不过）")
        bad += 1
sys.exit(1 if bad else 0)
PY
}

gy_header() {
  local files hdr_out hdr_rc
  if ! command -v python3 >/dev/null 2>&1; then
    if [ "${CI:-}" = "true" ] || [ "${RR3_CI_STRICT:-}" = "1" ]; then
      printf 'FAIL  ⑨-y python3 缺位——ESP 协议头字段门在 CI 不可跳过（fail-closed）\n'
      fail=1
    else
      printf 'SKIP  ⑨-y python3 缺位——ESP 协议头字段门不执行（本机跳过；CI 内缺工具即红）\n'
    fi
    return
  fi
  files="$(python3 ci/audit/workspace_files.py '*.rs' 2>&1)" || {
    printf 'FAIL  ⑨-y 工作区枚举失败（ESP 协议头门失效）：%s\n' \
      "$(printf '%s' "$files" | head -2)"
    fail=1
    return
  }
  files="$(printf '%s\n' "$files" | grep -E '^rock3-tools/.*/(esp|espidf)[^/]*/src/.*\.rs$' | sort -u)"
  if [ -z "$files" ]; then
    printf 'FAIL  ⑨-y ESP 专用工程枚举打空（门禁失效，不放行）\n'
    fail=1
    return
  fi
  hdr_out="$(gy_header_parse $files 2>&1)"
  hdr_rc=$?
  if [ "$hdr_rc" -eq 0 ]; then
    printf 'PASS  ⑨-y 协议头字段齐全（ESP 专用工程 Rr3Header 构造均带 payload_crc32，结构解析 %s 件）\n' \
      "$(printf '%s\n' "$files" | grep -c .)"
  else
    printf '%s\n' "$hdr_out"
    fail=1
  fi
}

gy_selftest() {
  local td ok=0
  td="$(mktemp -d)" || return 1
  printf 'fn f() {\n    let _s = "payload_crc32";\n    let _x = Rr3Header {\n    };\n}\n' > "$td/bad.rs"
  printf 'fn f() {\n    let _x = Rr3Header {\n        payload_crc32: 0,\n    };\n}\n' > "$td/good.rs"
  if gy_header_parse "$td/bad.rs" >/dev/null 2>&1; then
    echo "FAIL  ⑨-y 自检：注释/串里的 payload_crc32 仍被当字段（假绿）"
    ok=1
  else
    echo "PASS  ⑨-y 自检：结构解析拦截缺字段构造（注释/串不算）"
  fi
  if gy_header_parse "$td/good.rs" >/dev/null 2>&1; then
    echo "PASS  ⑨-y 自检：合法构造放行"
  else
    echo "FAIL  ⑨-y 自检：合法构造被误伤"
    ok=1
  fi
  local bd="$td/win" b="$td/bin"
  mkdir -p "$bd/ci/baseline" "$b"
  printf '0\n' > "$bd/ci/baseline/gate-win-baseline.txt"
  printf '#!/usr/bin/env bash\necho x86_64-pc-windows-msvc\n' > "$b/rustup"
  printf '#!/usr/bin/env bash\necho "error: failed to get foo as a dependency"\nexit 101\n' > "$b/cargo"
  chmod +x "$b/rustup" "$b/cargo"
  if ( cd "$bd" && PATH="$b:$PATH" gy_log="$td/w.log" gate_y_fail=0 fail=0 \
       && gy_windows >/dev/null && [ "$gate_y_fail" -eq 1 ] ); then
    echo "PASS  ⑨-y 自检：cargo 非编译错误失败 fail-closed（红 crate 0 不放行）"
  else
    echo "FAIL  ⑨-y 自检：cargo 非编译错误失败被当 0 红放行"
    ok=1
  fi
  printf '1\n' > "$bd/ci/baseline/gate-win-baseline.txt"
  printf '%s\n' '#!/usr/bin/env bash' \
    "echo 'error: could not compile \`foo\` (lib) due to 1 previous error'" \
    'exit 101' > "$b/cargo"
  if ( cd "$bd" && PATH="$b:$PATH" gy_log="$td/w.log" gate_y_fail=0 fail=0 \
       && gy_windows >/dev/null && [ "$gate_y_fail" -eq 0 ] && [ "$gy_red" -eq 1 ] ); then
    echo "PASS  ⑨-y 自检：已知红 crate 在基线内放行"
  else
    echo "FAIL  ⑨-y 自检：已知红 crate 在基线内被误伤"
    ok=1
  fi
  rm -rf "$td"
  return "$ok"
}

rr3_step_9y() {
  gate_y_fail=0
  gy_log="$(mktemp)" || { echo "ERROR: mktemp 失败。" >&2; exit 1; }
  gy_windows
  rm -f "$gy_log"
  if [ "$gate_y_fail" -ne 0 ]; then
    fail=1
  fi
  gy_header
}

if [ "${BASH_SOURCE[0]}" = "$0" ] && [ "${1:-}" = "--self-test" ]; then
  gy_selftest
  exit $?
fi
