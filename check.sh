#!/bin/sh
# Every check: types, inline tests, proofs, then the end-to-end tests.
cd "$(dirname "$0")" || exit 1
fail=0
for f in ohmyailang/*.ail docs/demo/*.ail; do
  out=$(ailang check "$f" 2>&1) || { echo "$out"; fail=1; }
done
for f in extensions/*.ail; do
  out=$(AILANG_RELAX_MODULES=1 ailang check "$f" 2>&1) || { echo "$out"; fail=1; }
done
[ $fail = 0 ] || exit 1
for m in text policy session tools worker model loop main helpers compact rewind view ui brand tern agui acp own pages permit picking replay; do
  out=$(ailang test "ohmyailang/$m.ail" 2>&1) || { echo "$out"; fail=1; }
done
for m in screen model take record; do
  out=$(ailang test "docs/demo/$m.ail" 2>&1) || { echo "$out"; fail=1; }
done
for m in policy; do
  out=$(ailang verify --strict "ohmyailang/$m.ail" 2>&1) || { echo "$out"; fail=1; }
done
uvx --with pytest --with pytest-xdist --with pyte --with pytest-timeout pytest -q -o tmp_path_retention_policy=failed --timeout 60 -n 6 tests || fail=1
exit $fail
