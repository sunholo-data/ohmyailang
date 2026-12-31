#!/bin/sh
# Every check: types, inline tests, proofs, then the end-to-end tests.
#   ./check.sh             all of it
#   ./check.sh static      all but the end-to-end tests
#   ./check.sh tests 2/4   the second of four parts of the end-to-end tests
# OMA_JOBS says how many run side by side.
cd "$(dirname "$0")" || exit 1
jobs=${OMA_JOBS:-6}
what=${1:-all}
case $what in all | static | tests) ;; *) echo "usage: ./check.sh [static | tests [PART/PARTS]]" >&2; exit 2 ;; esac

# Runs a command for each name it reads. Says what a failed one printed, and is then false itself.
each() {
  xargs -P "$jobs" -I '{}' sh -c 'out=$('"$1"' 2>&1) || { printf "%s\n%s\n" "{}" "$out"; exit 1; }'
}

if [ "$what" != tests ]; then
  fail=0
  ls ohmyailang/*.ail docs/demo/*.ail tests/*.ail | each 'ailang check "{}"' || fail=1
  ls extensions/*.ail | each 'AILANG_RELAX_MODULES=1 ailang check "{}"' || fail=1
  [ $fail = 0 ] || exit 1
  {
    for m in text policy session tools worker model loop main helpers compact rewind view ui brand tern agui acp own pages permit picking replay usage; do echo "ohmyailang/$m.ail"; done
    for m in screen model take record; do echo "docs/demo/$m.ail"; done
    echo "tests/readme_packages.ail"
  } | each 'ailang test "{}"' || fail=1
  for m in policy; do echo "ohmyailang/$m.ail"; done | each 'ailang verify --strict "{}"' || fail=1
  echo "tests/readme_packages.ail" | each 'ailang run --caps FS,IO --no-print --entry main "{}"' || fail=1
  [ $fail = 0 ] || exit 1
  [ "$what" = all ] || exit 0
fi
OMA_PART=${2:-} exec uvx --with pytest --with pytest-xdist --with pyte --with pytest-timeout pytest -q -o tmp_path_retention_policy=failed --timeout "${OMA_TEST_SECONDS:-60}" -n "$jobs" tests
