#!/bin/sh
# Every check: types, inline tests, proofs, then the end-to-end tests.
cd "$(dirname "$0")" || exit 1
fail=0
for f in ohmyailang/*.ail; do
  out=$(ailang check "$f" 2>&1) || { echo "$out"; fail=1; }
done
for f in extensions/*.ail; do
  out=$(AILANG_RELAX_MODULES=1 ailang check "$f" 2>&1) || { echo "$out"; fail=1; }
done
[ $fail = 0 ] || exit 1
for m in text lines policy session tools extensions worker main models helpers compact view brand tern; do
  out=$(ailang test "ohmyailang/$m.ail" 2>&1) || { echo "$out"; fail=1; }
done
for m in policy lines text; do
  out=$(ailang verify --strict "ohmyailang/$m.ail" 2>&1) || { echo "$out"; fail=1; }
done
uvx --with pytest --with pytest-xdist --with pyte --with pytest-timeout pytest -q -o tmp_path_retention_policy=failed --timeout 60 -n 6 tests || fail=1
exit $fail
