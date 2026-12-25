#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 旧烧录脚本映射门（S42-5）：映射契约/脚本在位/能力非空/legacy 标头/语法，
# 以及 S49 对表后的状态收口与发布清单标记词形一致性。
set -euo pipefail

ROOT="${RR3_LEGACY_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
MAP="$ROOT/rock3-contracts/deploy/legacy-flash-map.toml"

selftest() {
  local tmp rc=0
  tmp=$(mktemp -d "${TMPDIR:-/tmp}/rr3-legacy-check.XXXXXX")
  trap 'rm -rf "${tmp:-}"' EXIT
  mkdir -p "$tmp/rock3-contracts/deploy" "$tmp/rock3-tools/deploy" \
    "$tmp/rock3-tools/firmware/esp32-periph-base/src/boot" "$tmp/.github/workflows"
  cp "$MAP" "$tmp/rock3-contracts/deploy/"
  cp "$ROOT/rock3-tools/deploy/README.md" "$tmp/rock3-tools/deploy/"
  cp "$ROOT/rock3-tools/deploy/"{flash-esp32,flash-artifact,image-esp32,boot-verify,fw-set,image-pi4b}.sh \
    "$tmp/rock3-tools/deploy/"
  cp "$ROOT/rock3-tools/firmware/esp32-periph-base/src/boot/report.rs" \
    "$tmp/rock3-tools/firmware/esp32-periph-base/src/boot/"
  cp "$ROOT/rock3-tools/firmware/esp32-periph-base/src/boot.rs" \
    "$tmp/rock3-tools/firmware/esp32-periph-base/src/"
  cp "$ROOT/.github/workflows/publish.yml" "$tmp/.github/workflows/"
  RR3_LEGACY_ROOT="$tmp" bash "$0" >/dev/null 2>&1 \
    || { echo "FAIL  自检正例被拒" >&2; return 1; }
  sed -i '/--boot-marker "\[periph\] surface=esp-rs-std"/d' "$tmp/.github/workflows/publish.yml"
  if RR3_LEGACY_ROOT="$tmp" bash "$0" >/dev/null 2>&1; then
    echo "FAIL  自检负例（发布清单缺横幅标记）竞判通过" >&2; return 1
  fi
  cp "$ROOT/.github/workflows/publish.yml" "$tmp/.github/workflows/"
  sed -i '/--boot-marker "Linux version"/d' "$tmp/rock3-tools/deploy/image-pi4b.sh"
  if RR3_LEGACY_ROOT="$tmp" bash "$0" >/dev/null 2>&1; then
    echo "FAIL  自检负例（Pi 工厂镜像缺 Linux 标记）竞判通过" >&2; return 1
  fi
  cp "$ROOT/rock3-tools/deploy/image-pi4b.sh" "$tmp/rock3-tools/deploy/"
  cp "$MAP" "$tmp/rock3-contracts/deploy/legacy-flash-map.toml"
  sed -i 's/^status = "legacy-retained"/status = "wrapper-pending"/' \
    "$tmp/rock3-contracts/deploy/legacy-flash-map.toml"
  if RR3_LEGACY_ROOT="$tmp" bash "$0" >/dev/null 2>&1; then
    echo "FAIL  自检负例（映射残留 wrapper-pending）竞判通过" >&2; return 1
  fi
  echo "PASS  旧烧录映射自检：正例 + 三条负例（ESP 标记缺失 / Pi 标记缺失 / 状态未收口）成立"
  return "$rc"
}

if [ "${1:-}" = "--self-test" ]; then
  selftest
  exit $?
fi

python3 - "$ROOT" "$MAP" <<'PY'
import pathlib, sys, tomllib
root = pathlib.Path(sys.argv[1])
mp = pathlib.Path(sys.argv[2])
doc = tomllib.loads(mp.read_text(encoding="utf-8"))
bad = []
if doc.get("schema_version") != 1:
    bad.append("schema_version != 1")
rows = doc.get("legacy", [])
if not rows:
    bad.append("legacy 映射为空")
seen = set()
for row in rows:
    name = row.get("script", "")
    if name in seen:
        bad.append(f"重复脚本: {name}")
    seen.add(name)
    for k in ("path", "replacement", "status", "capabilities"):
        if not row.get(k):
            bad.append(f"{name} 缺 {k}")
    st = row.get("status", "")
    if st not in ("mapped", "legacy-retained"):
        bad.append(f"{name} status 未收口: {st}（S49 对表后只允许 mapped/legacy-retained）")
    if st == "legacy-retained":
        for k in ("reason", "retire_when"):
            if not row.get(k):
                bad.append(f"{name} legacy-retained 缺 {k}")
    p = root / str(row.get("path", ""))
    if not p.is_file():
        bad.append(f"{name} 脚本不存在: {p}")
        continue
    head = "\n".join(p.read_text(encoding="utf-8").splitlines()[:6])
    if "legacy-map:" not in head:
        bad.append(f"{name} 缺 legacy-map 标头")
    caps = row.get("capabilities", [])
    if not isinstance(caps, list) or not caps:
        bad.append(f"{name} capabilities 为空")
    for c in caps:
        if not c.get("name") or not c.get("maps_to") or not c.get("state"):
            bad.append(f"{name} capability 字段不全: {c}")
        if c.get("state") not in ("mapped", "adapter-pending", "wrapper-pending"):
            bad.append(f"{name} capability 状态非法: {c.get('state')}")
readme = root / "rock3-tools/deploy/README.md"
text = readme.read_text(encoding="utf-8") if readme.is_file() else ""
if "legacy-flash-map.toml" not in text:
    bad.append("deploy/README.md 未指向 legacy-flash-map.toml")
if bad:
    for b in bad:
        print(f"FAIL  {b}", file=sys.stderr)
    sys.exit(1)
print(f"PASS  旧烧录映射：{len(rows)} 脚本 / {sum(len(r.get('capabilities', [])) for r in rows)} 能力逐项有主（状态已收口）")

# ESP 发布清单标记必须与固件源码词形、boot-verify 判据一致（防止通用默认值漏配）。
fw = root / "rock3-tools/firmware/esp32-periph-base/src"
pub = root / ".github/workflows/publish.yml"
words = ["[periph] surface=esp-rs-std", "[periph] chip=esp32 ", "[periph] chip=esp32s3 ",
         "启动失败", "显式停机"]
srcs = [fw / "boot/report.rs", fw / "boot.rs"]
src_text = "\n".join(s.read_text(encoding="utf-8") for s in srcs if s.is_file())
miss = [w for w in words if w not in src_text]
if miss:
    print(f"FAIL  固件源码缺标记词形: {miss}", file=sys.stderr)
    sys.exit(1)
if not pub.is_file():
    print("FAIL  publish.yml 缺位", file=sys.stderr)
    sys.exit(1)
pub_text = pub.read_text(encoding="utf-8")
segs = pub_text.split("image-manifest-gen.py --target ")
for target, chip in (("esp32-classic", "esp32"), ("esp32-s3", "esp32s3")):
    seg = next((s for s in segs[1:] if s.startswith(target)), "")
    if not seg:
        print(f"FAIL  publish.yml 缺 {target} 清单生成段", file=sys.stderr)
        sys.exit(1)
    want = [
        '--boot-marker "[periph] surface=esp-rs-std"',
        f'--boot-marker "[periph] chip={chip} "',
        '--negative-marker "启动失败"',
        '--negative-marker "显式停机"',
    ]
    lack = [w for w in want if w not in seg]
    if lack:
        print(f"FAIL  {target} 发布清单标记未对齐固件词形: {lack}", file=sys.stderr)
        sys.exit(1)
print("PASS  ESP 发布清单标记与固件词形/boot-verify 判据一致（classic/S3）")
lines = pub_text.splitlines()
for i, line in enumerate(lines):
    if "python3 rock3-tools/deploy/image-manifest-gen.py" not in line:
        continue
    blk = [line]
    j = i
    while blk[-1].rstrip().endswith("\\") and j + 1 < len(lines):
        j += 1
        blk.append(lines[j])
    joined = "\n".join(blk)
    if "distro-bundle" in joined and '--boot-marker "Linux version"' not in joined:
        print("FAIL  distro 发布清单缺显式 Linux 启动标记", file=sys.stderr)
        sys.exit(1)
pi_sh = root / "rock3-tools/deploy/image-pi4b.sh"
if '--boot-marker "Linux version"' not in pi_sh.read_text(encoding="utf-8"):
    print("FAIL  Pi 工厂镜像生成缺显式 Linux 启动标记", file=sys.stderr)
    sys.exit(1)
print("PASS  distro/Pi 发布清单显式 Linux 启动标记在位")
PY

while IFS= read -r s; do
  bash -n "$ROOT/$s" || { echo "FAIL  语法错误: $s" >&2; exit 1; }
done < <(python3 - "$MAP" <<'PY'
import sys, tomllib
d = tomllib.loads(open(sys.argv[1], encoding="utf-8").read())
for r in d.get("legacy", []):
    print(r["path"])
PY
)
echo "PASS  旧脚本语法检查通过"
