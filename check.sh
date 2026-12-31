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

# Interleave checks and inline tests in one queue so OMA_JOBS caps their combined load.
static_jobs() {
  printf 'check %s\n' ohmyailang/*.ail docs/demo/*.ail tests/*.ail extensions/*.ail
  for m in text policy session tools worker model loop main helpers compact rewind view ui brand tern agui acp own pages permit picking replay usage context; do
    echo "test ohmyailang/$m.ail"
  done
  for m in screen model take record; do echo "test docs/demo/$m.ail"; done
  echo "test tests/readme_packages.ail"
  echo "verify ohmyailang/policy.ail"
  echo "run tests/readme_packages.ail"
}

if [ "$what" != tests ]; then
  static_jobs | sort -k2 | xargs -P "$jobs" -n 2 sh -c '
    case "$2" in extensions/*) export AILANG_RELAX_MODULES=1 ;; esac
    case "$1" in
      verify) set -- verify --strict "$2" ;;
      run) set -- run --caps FS,IO --no-print --entry main "$2" ;;
    esac
    out=$(ailang "$@" 2>&1) || { printf "%s\n%s\n" "ailang $*" "$out"; exit 1; }
  ' sh || exit 1
  [ "$what" = all ] || exit 0
fi
OMA_PART=${2:-} exec uvx --with pytest --with pytest-xdist --with pyte --with pytest-timeout pytest -q --durations=30 -o tmp_path_retention_policy=failed --timeout "${OMA_TEST_SECONDS:-60}" -n "$jobs" tests
