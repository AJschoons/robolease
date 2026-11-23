#!/bin/bash
# Run every tests/test_*.py suite, then the personal-details check over the tree and over
# main..HEAD. Prints one `<module>: OK` or `<module>: FAILED (...)` line per suite and ends
# `EXIT=<n>`, n being the script's own exit status.

PYTHON=/usr/bin/python3

cd "$(dirname "$0")/.." || exit 1

status=0
suite_log=$(mktemp)
trap 'rm -f "$suite_log"' EXIT

for suite in tests/test_*.py; do
    [ -e "$suite" ] || continue
    module=$(basename "$suite" .py)
    "$PYTHON" -m unittest "tests.$module" >"$suite_log" 2>&1
    suite_status=$?
    verdict=$(grep -E '^(OK|FAILED)( \(.*\))?$' "$suite_log" | tail -n 1)
    if [ "$suite_status" -eq 0 ] && [ "${verdict%% *}" = "OK" ]; then
        echo "$module: $verdict"
        continue
    fi
    cat "$suite_log"
    case "$verdict" in
        FAILED*) echo "$module: $verdict" ;;
        *) echo "$module: FAILED (exit $suite_status, verdict '${verdict:-none}')" ;;
    esac
    status=1
done

"$PYTHON" tools/check_personal_details.py || status=1
"$PYTHON" tools/check_personal_details.py --commits main..HEAD || status=1

echo "EXIT=$status"
exit "$status"
