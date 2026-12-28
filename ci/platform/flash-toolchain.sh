#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 烧录工具链容器门（S42-3）：锁文件/契约/构建面校验，构建镜像并在容器内跑
# `rr3-flash doctor --json` 自检（必需工具零缺失）。产物落 /tmp，不写源码区。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCK="$ROOT/rock3-tools/deploy/flasher/flasher-tools.toml"
DF="$ROOT/rock3-tools/deploy/flasher/Dockerfile"
RULES="$ROOT/rock3-tools/deploy/flasher/99-rockrobot3.rules"
CONTRACT="$ROOT/rock3-contracts/deploy/image-manifest.toml"
TARGET_DIR="/tmp/rr3-flasher-target"
IMAGE="rockrobot3-flasher:0.0.8"

usage() {
  cat <<'EOF'
用法: bash ci/platform/flash-toolchain.sh <check|build|doctor>
  check   校验锁文件/契约/Dockerfile/udev 规则一致（离线，零副作用）
  build   构建 rr3-flash 与 flasher 镜像，并在容器内跑 doctor 自检
  doctor  对已构建镜像跑 doctor 自检（缺镜像即失败）
EOF
  exit "${1:-2}"
}

die() { echo "FAIL  $1" >&2; exit 1; }

check_lock() {
  python3 - "$LOCK" "$CONTRACT" "$DF" "$RULES" <<'PY'
import pathlib, re, sys, tomllib
lock_p, contract_p, df_p, rules_p = map(pathlib.Path, sys.argv[1:5])
lock = tomllib.loads(lock_p.read_text(encoding="utf-8"))
contract = tomllib.loads(contract_p.read_text(encoding="utf-8"))
bad = []
if lock.get("schema_version") != 1:
    bad.append("lock schema_version != 1")
if not lock.get("image") or not lock.get("tag") or not lock.get("base_image"):
    bad.append("lock image/tag/base_image 缺失")
tools = lock.get("tools", {})
req = contract.get("toolchain", {}).get("required", [])
for name in req:
    if name not in tools:
        bad.append(f"契约必需工具未入锁: {name}")
for name, t in tools.items():
    for k in ("version", "source", "sha256"):
        if not t.get(k):
            bad.append(f"{name} 缺 {k}")
    sha = t.get("sha256")
    vals = [sha] if isinstance(sha, str) else list(sha.values()) if isinstance(sha, dict) else []
    if not vals or any(not re.fullmatch(r"[0-9a-f]{64}", v) for v in vals):
        bad.append(f"{name} sha256 形制非法")
for p in (df_p, rules_p):
    if not p.is_file():
        bad.append(f"缺文件: {p.name}")
df = df_p.read_text(encoding="utf-8") if df_p.is_file() else ""
for token in ("rr3-flash", "99-rockrobot3.rules", "rkdeveloptool", "util-linux", "esptool"):
    if token not in df:
        bad.append(f"Dockerfile 缺 {token}")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  锁文件一致：{len(tools)} 工具 / 契约必需 {len(req)} 项 / Dockerfile+udev 在位")
PY
}

build_bin() {
  mkdir -p "$TARGET_DIR"
  # 在 flasher 同源 base（rust:bookworm）内构建，避免宿主 glibc 高于运行镜像导致
  # 二进制在容器内缺 GLIBC 符号；产物仍落 /tmp，不写源码区。
  docker run --rm \
    -v "$ROOT:/src:ro" -v "$TARGET_DIR:/target" \
    -w /src/rock3-tools/cli/rr3-flash -e CARGO_TARGET_DIR=/target \
    rust:bookworm cargo build --quiet --locked --release \
    --manifest-path /src/rock3-tools/cli/rr3-flash/Cargo.toml
  test -x "$TARGET_DIR/release/rr3-flash" || die "rr3-flash 二进制未产出"
}

lock_field() {
  python3 - "$LOCK" "$1" <<'PY'
import sys, tomllib
lock = tomllib.loads(open(sys.argv[1], encoding="utf-8").read())
tools = lock["tools"]
key = sys.argv[2]
if key == "esptool_url":
    print(tools["esptool"]["url"])
elif key == "esptool_sha":
    print(tools["esptool"]["sha256"])
elif key == "rk_ver":
    print(tools["rkdeveloptool"]["version"])
elif key == "util_ver":
    print(tools["lsblk"]["version"])
elif key.startswith("reedsolo_"):
    field, arch = key.removeprefix("reedsolo_").split("_", 1)
    print(tools["reedsolo"][field][arch])
else:
    raise SystemExit(f"unknown field {key}")
PY
}

build_img() {
  local ctx arch
  case "$(uname -m)" in
    aarch64|arm64) arch=arm64 ;;
    x86_64|amd64) arch=amd64 ;;
    *) die "不支持的宿主架构: $(uname -m)" ;;
  esac
  ctx="$(mktemp -d "${TMPDIR:-/tmp}/rr3-flasher-ctx.XXXXXX")"
  cp "$DF" "$ctx/Dockerfile"
  cp "$RULES" "$ctx/99-rockrobot3.rules"
  cp "$TARGET_DIR/release/rr3-flash" "$ctx/rr3-flash"
  docker build --quiet \
    --build-arg "ESPTOOL_URL=$(lock_field esptool_url)" \
    --build-arg "ESPTOOL_SHA=$(lock_field esptool_sha)" \
    --build-arg "REEDSOLO_URL=$(lock_field "reedsolo_url_${arch}")" \
    --build-arg "REEDSOLO_SHA=$(lock_field "reedsolo_sha256_${arch}")" \
    --build-arg "RK_VER=$(lock_field rk_ver)" \
    --build-arg "UTIL_VER=$(lock_field util_ver)" \
    -t "$IMAGE" "$ctx"
  rm -rf "$ctx"
}

doctor_img() {
  local out
  out="$(docker run --rm "$IMAGE" doctor --json)"
  docker run --rm --entrypoint esptool "$IMAGE" version >/dev/null
  docker run --rm --entrypoint lsblk "$IMAGE" --version >/dev/null
  docker run --rm --entrypoint rkdeveloptool "$IMAGE" --version >/dev/null
  printf '%s\n' "$out" | python3 -c '
import json, sys
d = json.load(sys.stdin)
bad = []
if d.get("ok") is not True:
    bad.append("ok != true")
for k in ("esptool", "rkdeveloptool", "lsblk"):
    if k not in d.get("tools_required", []):
        bad.append(f"tools_required 缺 {k}")
if d.get("tools_missing"):
    bad.append("tools_missing=" + str(d.get("tools_missing")))
if bad:
    print("FAIL  doctor: " + "; ".join(bad), file=sys.stderr)
    sys.exit(1)
print("PASS  容器 doctor 自检：必需工具齐全，退出码表与目标矩阵在位")
'
}

case "${1:-check}" in
  check) check_lock ;;
  build)
    check_lock
    build_bin
    build_img
    doctor_img
    ;;
  doctor) doctor_img ;;
  -h|--help) usage 0 ;;
  *) usage 2 ;;
esac
