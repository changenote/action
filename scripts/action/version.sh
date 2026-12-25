#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=scripts/action/inputs.sh
source "${BASH_SOURCE[0]%/*}/inputs.sh"
validate_pr_inputs
setup
if [[ -n ${GITHUB_REF:-} ]]; then
  [[ $GITHUB_REF == "refs/heads/$base" ]] || fail 'Run PR management on its selected base branch.'
fi
branch="changenote-release/$base"
git check-ref-format "refs/heads/$branch" || fail 'Base branch cannot form a release branch.'
marker='<!-- changenote-release-pr -->'
gh api --paginate --slurp "repos/$GITHUB_REPOSITORY/pulls?state=all&per_page=100" > "$temp/pulls.json"
jq --arg branch "$branch" --arg base "$base" --arg repo "$GITHUB_REPOSITORY" --arg marker "$marker" \
  '[.[][] | select(.head.ref == $branch and .base.ref == $base and .head.repo.full_name == $repo) | select((.body // "") | startswith($marker))]' \
  "$temp/pulls.json" > "$temp/managed.json"
# A similarly named unmarked PR does not establish ownership.
unmanaged=$(jq --arg branch "$branch" --arg base "$base" --arg repo "$GITHUB_REPOSITORY" --arg marker "$marker" \
  '[.[][] | select(.state == "open" and .head.ref == $branch and .base.ref == $base and .head.repo.full_name == $repo) | select(((.body // "") | startswith($marker)) | not)] | length' "$temp/pulls.json")
[[ $unmanaged == 0 ]] || fail 'Release branch has an unmanaged open PR.'
jq '[.[] | select(.state == "open")]' "$temp/managed.json" > "$temp/open.json"
[[ $(jq length "$temp/open.json") -le 1 ]] || fail 'Multiple managed PRs exist.'
number=$(jq -r '.[0].number // empty' "$temp/open.json")
listing=$(remote_git ls-remote --heads "$remote_url" "refs/heads/$branch")
previous=$(awk '{print $1}' <<< "$listing")
if [[ -n $previous ]]; then
  [[ $(jq length "$temp/managed.json") -gt 0 ]] || fail 'Existing release branch has no managed PR history.'
  remote_git fetch --no-tags "$remote_url" "refs/heads/$branch"
fi
checkout_work "$base_sha"
"$cli" status > "$temp/plan.json"
output pr-number "${number:-}"
output pr-operation none
if [[ $(jq length "$temp/plan.json") == 0 ]]; then
  output has-notes false
  if [[ -n $number ]]; then
    printf '{"state":"closed"}\n' > "$temp/request.json"
    gh api --method PATCH "repos/$GITHUB_REPOSITORY/pulls/$number" --input "$temp/request.json" >/dev/null
    output pr-operation closed
  fi
  exit 0
fi
output has-notes true
generator=$(changelog_generator)
version_args=()
case $generator in
  github)
    jq -e --arg repo "$GITHUB_REPOSITORY" '
      .changelog |
      ((.source_repository_url // .source_repository) | ascii_downcase) == ("https://github.com/" + ($repo | ascii_downcase))
    ' .changenote/config.json >/dev/null || fail 'GitHub changelog repository URL must match GITHUB_REPOSITORY.'
    version_args+=(--github-base "$base")
    ;;
  script)
    [[ ${INPUT_ALLOW_CHANGELOG_SCRIPT-false} == true ]] || fail "Set allow-changelog-script to 'true' only for a trusted changelog generator."
    validate_event
    version_args+=(--allow-changelog-script)
    ;;
esac
details="$temp/plan.json"
detail_args=()
if [[ $generator == native ]]; then detail_args+=(--include-note-sections); fi
# Do not impose UTF-8 note paths on historical configurations without linked groups.
if jq -e '((.linked // []) | length > 0) or any(.release.version_groups[]?; .mode == "linked")' \
  .changenote/config.json >/dev/null; then
  detail_args+=(--include-note-paths)
fi
if [[ ${#detail_args[@]} -gt 0 ]]; then
  details="$temp/details.json"
  "$cli" status "${detail_args[@]}" > "$details"
fi
"$cli" version "${version_args[@]}" > "$temp/applied.json"
jq -e --slurpfile expected "$temp/plan.json" '. == $expected[0]' "$temp/applied.json" >/dev/null || fail 'Version output differs from status.'
if [[ $generator != native ]]; then
  # Offline status is only a preview. Read every generated body before pushing.
  jq -c '.[]' "$details" | while IFS= read -r item; do
    release_notes "$item" > "$temp/entry.md"
    jq -ce --rawfile body "$temp/entry.md" '
      if ($body | test("\\S")) then . + {generated_body: ($body | rtrimstr("\n"))}
      else error("Empty generated changelog body") end
    ' <<< "$item"
  done | jq -s . > "$temp/generated.json"
  details="$temp/generated.json"
fi
jq -r --arg marker "$marker" --arg base "$base" '
  def changes:
    (if has("linked_group") then "Linked version baseline: " + .linked_group.base_version + ". Only packages with release causes are included.\n\n" else "" end) +
    if has("generated_body") then .generated_body
    elif (.notes | length) == 0 then "Released with its fixed version group; no direct changes." else
    .note_sections | map(
      "### " + .title + "\n\n" +
      (.notes | map("- " + (split("\n") | join("\n  "))) | join("\n"))
    ) | join("\n\n") end;
  $marker + "\n\nThis PR was opened by the [changenote release](https://github.com/changenote/action) GitHub Action. Merge this PR when you are ready to release these versions. Post-merge commands or the publication Action can publish tags and GitHub Releases; registry publication uses caller-owned commands or workflows. If you are not ready to release, leave this PR open. New changenotes on `" + $base + "` update this PR.\n\n# Releases\n\n" +
  (map("## " + .package + "@" + .version + "\n\n" + changes) | join("\n\n"))
' "$details" > "$temp/body.md"
if [[ $(wc -c < "$temp/body.md") -gt 60000 ]]; then
  printf '%s\n\nRelease details exceed the PR body limit. See the changed version files and changelogs.\n' "$marker" > "$temp/body.md"
fi
stage_release "$temp/plan.json"
tree=$(git write-tree)
expected_head=$previous
# Equal trees can still have a stale base after a pending note is renamed.
if [[ -z $previous || $(git rev-parse "$previous^{tree}") != "$tree" ]] ||
  ! git merge-base --is-ancestor "$base_sha" "$previous"; then
  git commit -m "${INPUT_COMMIT_MESSAGE:-chore(release): version packages}"
  remote_git push --force-with-lease="refs/heads/$branch:$previous" "$remote_url" "HEAD:refs/heads/$branch"
  expected_head=$(git rev-parse HEAD)
fi
listing=$(remote_git ls-remote --heads "$remote_url" "refs/heads/$branch")
[[ $(awk '{print $1}' <<< "$listing") == "$expected_head" ]] || fail 'Release branch moved after generation.'
jq -n --arg title "${INPUT_PR_TITLE:-chore(release): version packages}" --rawfile body "$temp/body.md" \
  --arg base "$base" --arg head "$branch" '{title: $title, body: $body, base: $base, head: $head}' > "$temp/request.json"
if [[ -n $number ]]; then
  jq 'del(.head)' "$temp/request.json" > "$temp/update.json"
  gh api --method PATCH "repos/$GITHUB_REPOSITORY/pulls/$number" --input "$temp/update.json" >/dev/null
  if [[ ${INPUT_PR_DRAFT:-} == always ]] && ! jq -e '.[0].draft == true' "$temp/open.json" >/dev/null; then
    node_id=$(jq -er '.[0].node_id | select(type == "string" and length > 0)' "$temp/open.json")
    jq -n --arg id "$node_id" '{
      query: "mutation($id: ID!) { convertPullRequestToDraft(input: {pullRequestId: $id}) { pullRequest { id isDraft } } }",
      variables: {id: $id}
    }' > "$temp/draft-request.json"
    gh api --method POST graphql --input "$temp/draft-request.json" > "$temp/draft-response.json"
    jq -e --arg id "$node_id" '.data.convertPullRequestToDraft.pullRequest | .id == $id and .isDraft == true' "$temp/draft-response.json" >/dev/null || fail 'Draft conversion did not return the managed draft PR.'
  fi
  output pr-operation updated
else
  jq --argjson draft "$([[ -n ${INPUT_PR_DRAFT:-} ]] && printf true || printf false)" '. + {draft: $draft}' "$temp/request.json" > "$temp/create-request.json"
  if ! gh api --method POST "repos/$GITHUB_REPOSITORY/pulls" --input "$temp/create-request.json" > "$temp/created.json"; then
    # The API can succeed remotely but lose its response. Check before rollback.
    gh api --paginate --slurp "repos/$GITHUB_REPOSITORY/pulls?state=open&per_page=100" > "$temp/rechecked.json"
    number=$(jq -r --arg branch "$branch" --arg base "$base" --arg repo "$GITHUB_REPOSITORY" --arg marker "$marker" \
      '[.[][] | select(.state == "open" and .head.ref == $branch and .base.ref == $base and .head.repo.full_name == $repo) | select((.body // "") | startswith($marker))][0].number // empty' "$temp/rechecked.json")
    if [[ -z $number ]]; then
      if [[ -z $previous ]]; then
        # Delete only the new branch from this run, and only if it has not moved.
        pushed=$(git rev-parse HEAD)
        remote_git push --force-with-lease="refs/heads/$branch:$pushed" "$remote_url" ":refs/heads/$branch"
      fi
      fail 'PR creation failed. Check pull requests write permission and repository settings.'
    fi
  else
    number=$(jq -er '.number' "$temp/created.json")
  fi
  output pr-number "$number"
  output pr-operation created
fi
