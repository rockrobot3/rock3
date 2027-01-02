#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# ⑪ 豁免账门步骤体：先自检后执法 / python3 缺位显式 SKIP（批915 自 check.sh 编排区下沉）。step 标题与调用序仍住 check.sh。

# ⑪ 豁免账（批699 立、批700 扩到 unused_imports）：`#[allow(dead_code)]` 与
# `#[allow(unused_imports)]` 是唯一能把"没人用"合法化的写法——批688 的人工裁定
# （12 处全保留、触发条件入册）当时没有机器载体，下一个人再加一处不会有任何提示。
# 门体：先自检（六例夹具）再执法（逐文件逐 kind 比对账本）；账缺项 / 源码多出 /
# 条数不符任一即红，账打空即门禁失效。`cfg_attr(not(...), allow(...))` 是平台条件
# 编译（非 unix 目标字段不可达），不进账。

rr3_step_11() {
  if command -v python3 >/dev/null 2>&1; then
    run_audit "⑪ 豁免账自检" python3 ci/audit/allow_ledger.py --self-test
    run_audit "⑪ 豁免账" python3 ci/audit/allow_ledger.py
    run_audit "⑪ unsafe 台账自检" python3 ci/audit/unsafe_ledger.py --self-test
    run_audit "⑪ unsafe 台账" python3 ci/audit/unsafe_ledger.py
    run_audit "⑪ unsafe 边界白名单自检" python3 ci/audit/ffi_boundary.py --self-test
    run_audit "⑪ unsafe 边界白名单" python3 ci/audit/ffi_boundary.py
    run_audit "⑪ 性能基线门自检" python3 ci/audit/perf_baseline.py --self-test
    run_audit "⑪ 覆盖率棘轮自检" python3 ci/audit/coverage_sum.py --self-test
    run_audit "⑪ 语义重复门自检" python3 ci/audit/semdup.py --self-test
    run_audit "⑪ 语义重复门" python3 ci/audit/semdup.py
  else
    printf 'SKIP  ⑪ python3 缺位——死码豁免账不执行（CI runner 自带 python3）\n'
  fi
}
