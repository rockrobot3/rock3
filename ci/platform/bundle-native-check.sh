#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# 板上原生件覆盖（RR3_BUNDLE_NATIVE_DIR）的包契约判据（批1179）。
#
# 为什么需要它：R13 的音频例外规定"ALSA 与 musl 全静态结构性互斥 → 交叉件在宿主档
# 落 placeholder，板上用带真后端的原生件覆盖进包"。`pack-bundle.sh` 的覆盖目录是
# 这条板侧约定的唯一入口，但此前**没有任何流水线执行过它**：覆盖件是否真的替换了
# 包内件、`BUNDLE_VERSION` 的 `natives=` 是否可追溯、覆盖目录缺件时是否回落交叉件，
# 全靠上板才发现——而"包里有件但装的是占位件"正是最难在板上看出来的故障面。
#
# 判据用**真产物**当覆盖件（不是桩）：两个模块互换对方的真二进制，哈希即可区分
# "覆盖生效"与"回落交叉件"；两种目录形状各验一处（`<dir>/<模块>/<模块>` 与
# `<dir>/<模块>/bin`）。负例两条：覆盖目录缺件 → 必须回落交叉件且 natives 为空；
# 覆盖件**架构不符**（宿主真 ELF 冒充目标架构原生件）→ 包契约必须红。
#
# 用法：bash ci/platform/bundle-native-check.sh <target-triple> <期望 ELF 架构串>
#       （前置：该三元组产物已构建；架构串与包契约同一口径，如 `ARM aarch64`）
# 退出：0 = 正/负例都成立；1 = 契约违约（逐项点名）；2 = 用法错误。
set -euo pipefail
cd "$(dirname "$0")/../.." # 仓根

TRIPLE=${1:-}
ARCH=${2:-}
[ -n "$TRIPLE" ] && [ -n "$ARCH" ] || {
  echo "用法: $0 <target-triple> <期望 ELF 架构串>" >&2
  exit 2
}
die() {
  echo "FAIL  $*" >&2
  exit 1
}
trap 'echo "FAIL  意外退出：${BASH_COMMAND}（行 ${LINENO}）" >&2' ERR

WORK=$(mktemp -d "${TMPDIR:-/tmp}/rr3-bundle-native.XXXXXX")
trap 'rm -rf "$WORK"' EXIT

. ci/lib/runtime-members.sh
. ci/lib/cargo-artifact.sh
MODS=$(rr3_modules .) || die "仓内模块清单缺席"
# brain 在 musl 腿既不构建也不进包（同一 R13 例外），覆盖面排除它。
PICK=$(printf '%s\n' "$MODS" | grep -vx brain)
M1=$(printf '%s\n' "$PICK" | sed -n 1p)
M2=$(printf '%s\n' "$PICK" | sed -n 2p)
[ -n "$M1" ] && [ -n "$M2" ] || die "可覆盖模块不足两件，覆盖面无法构造"

# 产物定位走共享单点（与 pack-bundle 同源），不复制第二套路径规则。
art() { (cd "rock3-modules/rr3-$1" && rr3_cargo_artifact "$TRIPLE" release "rr3-$1"); }
A1=$(art "$M1") || die "rr3-$M1 产物定位失败"
A2=$(art "$M2") || die "rr3-$M2 产物定位失败"
[ -f "$A1" ] && [ -f "$A2" ] || die "产物缺席（先构建 ${TRIPLE}）"

# 覆盖件互换：M1 走第二种形状（.../<模块>/bin），M2 走第一种（.../<模块>/<模块>）。
mkdir -p "$WORK/native/rr3-$M1" "$WORK/native/rr3-$M2"
cp "$A2" "$WORK/native/rr3-$M1/bin"
cp "$A1" "$WORK/native/rr3-$M2/rr3-$M2"

RR3_BUNDLE_NATIVE_DIR="$WORK/native" \
  bash rock3-tools/deploy/pack-bundle.sh "$TRIPLE" "$WORK/native.tar.gz" >/dev/null \
  || die "带覆盖目录的出包失败"
top=$(tar -tzf "$WORK/native.tar.gz" | sed -n '1s|/.*||p')
mkdir -p "$WORK/n"
tar -xzf "$WORK/native.tar.gz" -C "$WORK/n"
nv=$(sed -n 's/^natives=//p' "$WORK/n/$top/BUNDLE_VERSION")
for m in "rr3-$M1" "rr3-$M2"; do
  case ",$nv," in
  *",$m,"*) ;;
  *) die "BUNDLE_VERSION 的 natives 未记录 ${m}（实得 ${nv:-空}）" ;;
  esac
done
cmp -s "$WORK/n/$top/modules/rr3-$M1/rr3-$M1" "$WORK/native/rr3-$M1/bin" \
  || die "rr3-$M1 未被覆盖件替换（包里仍是交叉件）"
cmp -s "$WORK/n/$top/modules/rr3-$M2/rr3-$M2" "$WORK/native/rr3-$M2/rr3-$M2" \
  || die "rr3-$M2 未被覆盖件替换（包里仍是交叉件）"
# 正例二：覆盖后的包仍须过 A10 契约（覆盖件与交叉件同一套结构/架构断言）。
bash ci/platform/bundle-contract.sh "$WORK/native.tar.gz" "$TRIPLE" "$ARCH" >/dev/null \
  || die "带覆盖件的包未过 A10 契约"

# 负例一：覆盖目录在场但缺这两件 → 回落交叉件，且 natives 必须为空（不许静默记账）。
mkdir -p "$WORK/none"
RR3_BUNDLE_NATIVE_DIR="$WORK/none" \
  bash rock3-tools/deploy/pack-bundle.sh "$TRIPLE" "$WORK/cross.tar.gz" >/dev/null \
  || die "空覆盖目录的出包失败"
top2=$(tar -tzf "$WORK/cross.tar.gz" | sed -n '1s|/.*||p')
mkdir -p "$WORK/c"
tar -xzf "$WORK/cross.tar.gz" -C "$WORK/c"
nv2=$(sed -n 's/^natives=//p' "$WORK/c/$top2/BUNDLE_VERSION")
[ -z "$nv2" ] || die "覆盖目录缺件却记了 natives=${nv2}（回落语义被破坏）"
cmp -s "$WORK/c/$top2/modules/rr3-$M1/rr3-$M1" "$A1" \
  || die "缺覆盖件时应回落交叉件（rr3-$M1 内容不符）"

# 负例二：覆盖件**架构不符**（宿主 x86_64 的真 ELF 冒充目标架构原生件）——板侧误覆盖
# 的典型形态，包契约必须在出包处就红，不能等 rrd 在板上起不来。宿主与目标同架构时
# 该负例不适用（明说 SKIP，不冒充已验）。
if file -b /bin/true | grep -q "$ARCH"; then
  echo "SKIP  覆盖件架构不符负例：宿主与目标同为 ${ARCH}，无跨架构真件可借"
else
  mkdir -p "$WORK/badarch/rr3-$M1"
  cp /bin/true "$WORK/badarch/rr3-$M1/rr3-$M1"
  RR3_BUNDLE_NATIVE_DIR="$WORK/badarch" \
    bash rock3-tools/deploy/pack-bundle.sh "$TRIPLE" "$WORK/badarch.tar.gz" >/dev/null \
    || die "架构不符覆盖件的出包失败"
  if out=$(bash ci/platform/bundle-contract.sh "$WORK/badarch.tar.gz" "$TRIPLE" "$ARCH" 2>&1); then
    die "架构不符的覆盖件竟通过包契约（出包处必须红）"
  fi
  grep -q '架构不符' <<<"$out" || die "契约红但未点名架构不符：$(printf %s "$out" | tail -3)"
fi

echo "PASS  原生件覆盖：两形状生效且 natives 可追溯；缺件回落交叉件；架构不符被包契约拒（${TRIPLE}，覆盖 rr3-${M1} / rr3-${M2}）"
echo "::notice title=bundle-native::覆盖目录三例成立（rr3-${M1} 走 <dir>/<模块>/bin，rr3-${M2} 走 <dir>/<模块>/<模块>；缺件回落；架构不符被拒）"
