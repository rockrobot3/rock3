#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Pi4B 工厂整盘镜像构建冒烟（P-13 / S45）：合成 MBR+FAT16 基础盘 -> 锁定 digest ->
# 供给分区注入/回读 -> xz 压缩 -> 签名清单 -> digest 错拒路。
# 由 distro-smoke.sh ③-d 在容器内调用，依赖 rr3-flash、python3、xz、openssl。
set -euo pipefail

BIN=${1:-/tmp/rr3-target/release/rr3-flash}
[ -x "$BIN" ] || { echo "FAIL pi-image-smoke: 缺 rr3-flash 可执行文件: $BIN" >&2; exit 1; }
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIR=$(mktemp -d "${TMPDIR:-/tmp}/rr3-pi-img-smoke.XXXXXX")
trap 'rm -rf "$DIR"' EXIT

# 合成 9 MB MBR 盘：LBA 2048 起 16384 扇区 FAT16（空根目录，供 fatfs 写入供给）。
python3 - "$DIR/base.img" <<'PY'
import pathlib, struct, sys
p = pathlib.Path(sys.argv[1])
part_lba, total = 2048, 16384
disk = part_lba + total
buf = bytearray(disk * 512)
bs = part_lba * 512
buf[bs:bs + 3] = b"\xEB\x3C\x90"
buf[bs + 3:bs + 11] = b"MSDOS5.0"
struct.pack_into(
    "<HBHBHHBHHHII", buf, bs + 11,
    512, 1, 1, 2, 512, total, 0xF8, 64, 63, 255, part_lba, 0,
)
buf[bs + 36] = 0x80
buf[bs + 38] = 0x29
struct.pack_into("<I", buf, bs + 39, 0x12345678)
buf[bs + 43:bs + 54] = b"RR3SMOKE   "
buf[bs + 54:bs + 62] = b"FAT16   "
buf[bs + 510:bs + 512] = b"\x55\xAA"
fat = bs + 512
for i in range(2):
    off = fat + i * 64 * 512
    buf[off:off + 4] = b"\xF8\xFF\xFF\xFF"
mbr = 446
buf[mbr + 4] = 0x0C
struct.pack_into("<II", buf, mbr + 8, part_lba, total)
buf[510:512] = b"\x55\xAA"
p.write_bytes(buf)
PY

"$BIN" provision --target pi4b --sku pi4b-solo --sn SN0001 --channel factory \
  --profile pi4b-solo --out "$DIR/rr3-provision.toml" --json >/dev/null
python3 -c 'import secrets;print(secrets.token_hex(32))' >"$DIR/seed.hex"
chmod 600 "$DIR/seed.hex"
DIGEST=$(sha256sum "$DIR/base.img" | awk '{print $1}')

bash "$ROOT/rock3-tools/deploy/image-pi4b.sh" \
  --base "$DIR/base.img" --base-digest "sha256:$DIGEST" \
  --provision "$DIR/rr3-provision.toml" \
  --out "$DIR/rockrobot3-pi4b.img.xz" \
  --sign-key "$DIR/seed.hex" --rr3-flash "$BIN" \
  --version 0.0.8 --commit smoke --built-at 2026-12-25T00:00:00Z >/dev/null
test -s "$DIR/rockrobot3-pi4b.img.xz"
test -s "$DIR/image-manifest-pi4b.toml"
python3 - "$DIR/image-manifest-pi4b.toml" "$DIR/rockrobot3-pi4b.img.xz" <<'PY'
import hashlib, pathlib, sys, tomllib
doc = tomllib.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
if doc.get("target") != "pi4b" or doc.get("provision_schema") != "1":
    raise SystemExit("FAIL 清单 target/provision_schema 不符")
if not doc.get("signing", {}).get("signature"):
    raise SystemExit("FAIL 清单缺签名")
ver = doc.get("verify", {})
if ver.get("boot_markers") != ["Linux version"]:
    raise SystemExit(f"FAIL 清单 boot_markers 不符: {ver.get('boot_markers')}")
if "Kernel panic" not in ver.get("negative_markers", []):
    raise SystemExit("FAIL 清单 negative_markers 缺 Kernel panic")
art = doc["artifacts"][0]
sha = hashlib.sha256(pathlib.Path(sys.argv[2]).read_bytes()).hexdigest()
if art.get("name") != "rockrobot3-pi4b.img.xz" or art.get("sha256") != sha:
    raise SystemExit(f"FAIL 清单制品名/摘要不符: {art}")
print(f"PASS  工厂镜像清单签名与摘要一致: {art['name']} sha256={sha[:16]}…")
PY

# 负例：基础镜像 digest 不符必须拒绝且零输出。
BAD=$DIR/bad-digest
set +e
bash "$ROOT/rock3-tools/deploy/image-pi4b.sh" \
  --base "$DIR/base.img" --base-digest "sha256:$(printf '0%.0s' $(seq 1 64))" \
  --provision "$DIR/rr3-provision.toml" \
  --out "$BAD/rockrobot3-pi4b.img.xz" \
  --sign-key "$DIR/seed.hex" --rr3-flash "$BIN" >/dev/null 2>&1
rc=$?
set -e
[ "$rc" -eq 3 ] || { echo "FAIL pi-image-smoke: digest 错应退出 3，实得 $rc" >&2; exit 1; }
[ ! -e "$BAD" ] || { echo "FAIL pi-image-smoke: digest 错仍产生输出目录" >&2; exit 1; }
# 负例：digest 形制非法（64 位但含非 hex）须按形制拒，不得落"digest 不符"归因。
BAD2=$DIR/bad-shape
set +e
err=$(bash "$ROOT/rock3-tools/deploy/image-pi4b.sh" \
  --base "$DIR/base.img" --base-digest "sha256:$(printf 'g%.0s' $(seq 1 64))" \
  --provision "$DIR/rr3-provision.toml" \
  --out "$BAD2/rockrobot3-pi4b.img.xz" \
  --sign-key "$DIR/seed.hex" --rr3-flash "$BIN" 2>&1 >/dev/null)
rc=$?
set -e
[ "$rc" -eq 3 ] || { echo "FAIL pi-image-smoke: digest 形制非法应退出 3，实得 $rc" >&2; exit 1; }
grep -qF '形制须为 sha256:<64hex>' <<<"$err" ||
  { echo "FAIL pi-image-smoke: digest 形制非法未点名形制（${err}）" >&2; exit 1; }
[ ! -e "$BAD2" ] || { echo "FAIL pi-image-smoke: digest 形制非法仍产生输出目录" >&2; exit 1; }
# 负例：参数缺值须按用法错退出 2 并点名，不得落 ERR trap "意外退出"（S49-501）。
set +e
err=$(bash "$ROOT/rock3-tools/deploy/image-pi4b.sh" --base 2>&1 >/dev/null)
rc=$?
set -e
[ "$rc" -eq 2 ] || { echo "FAIL pi-image-smoke: 参数缺值应退出 2，实得 ${rc}（${err}）" >&2; exit 1; }
[ "$err" = 'FAIL  参数 --base 缺值（--help 查看用法）' ] ||
  { echo "FAIL pi-image-smoke: 参数缺值未按用法错归因（${err}）" >&2; exit 1; }
# 负例：符号链接父目录绕行写进源码区须拒（S49-433）。
ln -s "$ROOT/rock3-tools/deploy" "$DIR/sneak"
set +e
bash "$ROOT/rock3-tools/deploy/image-pi4b.sh" \
  --base "$DIR/base.img" --base-digest "sha256:$DIGEST" \
  --provision "$DIR/rr3-provision.toml" \
  --out "$DIR/sneak/rr3-sneak-out.img.xz" \
  --sign-key "$DIR/seed.hex" --rr3-flash "$BIN" >/dev/null 2>&1
rc=$?
set -e
[ "$rc" -eq 3 ] || { echo "FAIL pi-image-smoke: 源码区绕行应退出 3，实得 $rc" >&2; exit 1; }
[ ! -e "$ROOT/rock3-tools/deploy/rr3-sneak-out.img.xz" ] ||
  { echo "FAIL pi-image-smoke: 源码区绕行仍写出产物" >&2; exit 1; }
echo "  PASS Pi4B 工厂整盘镜像（供给注入回读 + xz + 签名清单 + digest 错拒路 + 源码区绕行拒）"
