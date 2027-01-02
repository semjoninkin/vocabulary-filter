#!/usr/bin/env bash
# SPDX-License-Identifier: CC0-1.0
#
# Apply repository settings. Safe to rerun: existing settings are replaced.
# Requires gh and jq, and administrator access to the repository.
#
#   bash .github/repo-settings.sh [OWNER/REPO]
#
# Without an argument, the repository is taken from the origin remote of the
# checkout containing this script.
#
# Both long-lived branches are protected first and verified before automatic
# deletion of merged branches is enabled, so that staging is preserved.
#
# Branches are required to be up to date before merging into staging, but not
# into main. Requiring this for main would make every staging-to-main merge
# commit require a staging sync after every release. All required checks still
# gate merges into main.
#
# Merge methods are limited per branch with repository rulesets: feature
# branches are squash-merged into staging, and staging is merged into main
# with a merge commit so that the two branches keep a common history. Each
# ruleset is found by name and replaced, or created when it does not exist.

set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

if [[ $# -gt 1 ]]; then
  echo "Expected at most one argument: OWNER/REPO" >&2
  exit 2
fi

if [[ $# -eq 1 ]]; then
  repo="$1"
else
  remote_url="$(git -C "$script_dir" remote get-url origin)"
  case "$remote_url" in
    https://github.com/*) repo="${remote_url#https://github.com/}" ;;
    git@github.com:*) repo="${remote_url#git@github.com:}" ;;
    ssh://git@github.com/*) repo="${remote_url#ssh://git@github.com/}" ;;
    *)
      echo "Cannot determine a GitHub repository from origin; pass OWNER/REPO." >&2
      exit 2
      ;;
  esac
  repo="${repo%.git}"
fi

if [[ ! "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]; then
  echo "Invalid repository: expected OWNER/REPO." >&2
  exit 2
fi

api() {
  gh api -H "Accept: application/vnd.github+json" -H "X-GitHub-Api-Version: 2022-11-28" "$@"
}

# GitHub Actions application ID.
actions_app_id=15368

protect_branch() {
  local branch="$1"
  local expected actual

  expected="$(jq -n --arg branch "$branch" --argjson app "$actions_app_id" '
    ["Semantic Filter Tests and Dry Run", "Stage 2 Dictionary Scoring", "validate", "Conda CPU Environment", "Docker Image Build & Test (environment)"]
    + (if $branch == "main" then ["PR into main must come from staging"] else [] end)
    | {
        required_status_checks: {
          strict: (if $branch == "main" then false else true end),
          checks: (map({context: ., app_id: $app}))
        },
        enforce_admins: true,
        required_pull_request_reviews: {
          dismiss_stale_reviews: false,
          require_code_owner_reviews: false,
          required_approving_review_count: 0,
          require_last_push_approval: false
        },
        restrictions: null,
        allow_force_pushes: false,
        allow_deletions: false
      }')"

  api --method PUT "repos/$repo/branches/$branch/protection" --input - <<<"$expected" >/dev/null
  actual="$(api "repos/$repo/branches/$branch/protection")"

  jq -e --argjson expected "$expected" '
    def checks: map({context: .context, app_id: .app_id}) | sort_by(.context);
    .required_status_checks.strict == $expected.required_status_checks.strict
    and ((.required_status_checks.checks | checks) == ($expected.required_status_checks.checks | checks))
    and .enforce_admins.enabled == true
    and .required_pull_request_reviews.required_approving_review_count == 0
    and .allow_force_pushes.enabled == false
    and .allow_deletions.enabled == false
  ' <<<"$actual" >/dev/null || {
    echo "Protection verification failed for $branch." >&2
    return 1
  }

  local protected
  protected="$(api "repos/$repo/branches/$branch" --jq '.protected')"
  if [[ "$protected" != "true" ]]; then
    echo "Branch $branch is not reported as protected." >&2
    return 1
  fi

  echo "Protected and verified: $branch"
}

set_merge_method() {
  local branch="$1" method="$2"
  local name="${branch}-merge-method"
  local expected id actual

  expected="$(jq -n --arg name "$name" --arg branch "$branch" --arg method "$method" '{
      name: $name,
      target: "branch",
      enforcement: "active",
      bypass_actors: [],
      conditions: {ref_name: {include: ["refs/heads/\($branch)"], exclude: []}},
      rules: [{
        type: "pull_request",
        parameters: {
          required_approving_review_count: 0,
          dismiss_stale_reviews_on_push: false,
          require_code_owner_review: false,
          require_last_push_approval: false,
          required_review_thread_resolution: false,
          allowed_merge_methods: [$method]
        }
      }]
    }')"

  id="$(api "repos/$repo/rulesets?per_page=100" \
    | jq -r --arg name "$name" '.[] | select(.name == $name) | .id')"

  if [[ -n "$id" ]]; then
    api --method PUT "repos/$repo/rulesets/$id" --input - <<<"$expected" >/dev/null
  else
    api --method POST "repos/$repo/rulesets" --input - <<<"$expected" >/dev/null
  fi

  actual="$(api "repos/$repo/rules/branches/$branch")"
  jq -e --arg method "$method" '
    [.[] | select(.type == "pull_request") | .parameters.allowed_merge_methods]
    == [[$method]]
  ' <<<"$actual" >/dev/null || {
    echo "Merge method verification failed for $branch." >&2
    return 1
  }

  echo "Merge method set and verified: $branch allows only $method"
}

protect_branch staging
protect_branch main
set_merge_method staging squash
set_merge_method main merge

deleted_setting="$(api --method PATCH "repos/$repo" -F delete_branch_on_merge=true --jq '.delete_branch_on_merge')"
actual_setting="$(api "repos/$repo" --jq '.delete_branch_on_merge')"
if [[ "$deleted_setting" != "true" || "$actual_setting" != "true" ]]; then
  echo "Automatic deletion of merged branches was not enabled." >&2
  exit 1
fi
echo "Automatic deletion of merged branches enabled."
