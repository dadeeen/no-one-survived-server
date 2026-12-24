#!/usr/bin/env bash
set -Eeuo pipefail

if (( $# != 1 )); then
  echo "Usage: check-image-vulnerabilities.sh TRIVY_JSON" >&2
  exit 2
fi

scan="$1"
if [[ ! -s "$scan" ]]; then
  echo "::error::Trivy result is missing or empty." >&2
  exit 1
fi

if ! summary="$(
  jq -ers '
    def has_fix: (.FixedVersion // "" | length) > 0;
    # Only public advisory identifiers belong in the workflow log.
    def advisory_ids:
      map(.VulnerabilityID |
        if type == "string" and test("\\A(CVE-[0-9]{4}-[0-9]{4,19}|GHSA-[a-z0-9]{4}(-[a-z0-9]{4}){2})\\z")
        then . else "unknown" end)
      | unique | if length == 0 then "-" else join(",") end;
    def valid_finding:
      type == "object"
      and (.Severity | IN("UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"))
      and ((.FixedVersion == null) or (.FixedVersion | type) == "string");
    def valid_result:
      type == "object"
      and (.Target | type) == "string"
      and (.Target | length) > 0
      and ((.Vulnerabilities == null) or
        ((.Vulnerabilities | type) == "array" and
          all(.Vulnerabilities[]; valid_finding)));
    if length != 1 then error("Expected one Trivy report") else .[0] end |
    if type == "object" and .SchemaVersion == 2
      and (.Results | type) == "array"
      and all(.Results[]; valid_result)
      and any(.Results[]; .Class == "os-pkgs" and .Type == "debian")
    then . else error("Invalid Trivy report") end |
    [.Results[] | (.Vulnerabilities // [])[]] as $findings |
    ($findings | map(select(.Severity == "HIGH" and has_fix))) as $high |
    ($findings | map(select(.Severity == "CRITICAL" and has_fix))) as $critical |
    ($findings | map(select(.Severity == "CRITICAL" and (has_fix | not)))) as $unfixed |
    [
      ($high | length), ($critical | length), ($unfixed | length),
      (($high + $critical) | advisory_ids), ($unfixed | advisory_ids)
    ] | @tsv
  ' "$scan" 2>/dev/null
)"; then
  echo "::error::Trivy result is invalid; vulnerability checks could not complete." >&2
  exit 1
fi
read -r high_fixed critical_fixed critical_unfixed fixed_ids unfixed_ids <<<"$summary"

if (( critical_unfixed > 0 )); then
  echo "::warning::Trivy reported $critical_unfixed CRITICAL findings without a published fix ($unfixed_ids). Review the risk manually."
fi
if (( high_fixed > 0 || critical_fixed > 0 )); then
  echo "::error::Container has $high_fixed HIGH and $critical_fixed CRITICAL findings with available fixes ($fixed_ids)."
  exit 1
fi

echo "Container vulnerability gate passed: no fixable HIGH/CRITICAL findings."
