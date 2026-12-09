# Profile telemetry maintenance

The profile shows a dated snapshot of public repositories owned by the account. The public count includes forks and archived repositories. The non-fork count excludes forks and includes archived non-forks. The latest public push is the newest returned public `PushEvent` by the account to a currently included repository. One push may contain multiple commits. GitHub's events endpoint returns a limited, delayed feed. Use GitHub's native calendar for contribution history. [Repository API](https://docs.github.com/en/rest/repos/repos#list-repositories-for-a-user) · [Events API](https://docs.github.com/en/rest/activity/events#list-public-events-for-a-user)

The versioned [snapshot](../assets/telemetry/github-events.json) includes the account, UTC capture time, endpoints, returned feed dates, inclusion policy, count breakdown and latest qualifying push. The SVG is generated from that snapshot and the design tokens. A refresh retains the existing snapshot and date when the displayed counts, push repository and push day stay the same. A feed error, unexpected response or incomplete pagination leaves the prior pair in place. A valid, explicitly empty response is eligible to update the display.

## Local verification and refresh

```powershell
python -B scripts/update_telemetry.py --check assets/telemetry
python -B -m unittest discover -s tests -p test_telemetry.py
$candidate = Join-Path ([IO.Path]::GetTempPath()) ("profile-telemetry-" + [guid]::NewGuid())
python -B scripts/update_telemetry.py --output $candidate
if ($LASTEXITCODE -ne 0) { throw "Telemetry collection failed" }
if (Test-Path -LiteralPath $candidate) {
    python -B scripts/update_telemetry.py --check $candidate
    if ($LASTEXITCODE -ne 0) { throw "Telemetry candidate validation failed" }
    # Review the two candidate files before optionally installing them.
    # python -B scripts/update_telemetry.py --apply $candidate
}
```

The collector uses Python 3.10+ and the standard library. It uses anonymous HTTPS by default. If an authorized token is needed for local rate limits, provide it through `PROFILE_TELEMETRY_TOKEN` using a secret manager. Requests with credentials are scoped to GitHub's API and redirects are rejected. The workflow does not require a personal access token. The local full-profile validator additionally uses Mistune and PyYAML, with Pillow for raster artwork.

## Hosted automation

**Update public profile telemetry** runs daily at 04:23 UTC and supports manual dispatch on `main`. The read-only collection job produces a short-lived artifact only when the visible metrics change. The publication job requires the repository variable `PROFILE_TELEMETRY_PUBLISH=true`, a successful changed candidate and the expected repository and branch. Publication validates the artifact again and uses the job's `GITHUB_TOKEN` for an ordinary push. The only staged paths are the two files in `assets/telemetry/`.

Keep the variable unset for a collect-only rollout or review-based maintenance. To stop all runs, disable the workflow in the Actions tab. If a branch ruleset rejects a bot commit, keep publication off and review or merge the validated telemetry pair through the repository's normal process.

To recover, identify the last successful commit and restore both telemetry files from that revision together in a new reviewed commit. Run `python -B scripts/update_telemetry.py --check assets/telemetry` before publishing. A normal revert also works for a commit that changed only those files. If a local process was abruptly interrupted mid-installation, validate the pair, clear its sibling refresh lock after confirming no writer remains, and reinstall the last valid pair.

Pinned official actions use Node 24 on the GitHub-hosted Ubuntu 24.04 runner. [Checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1) · [Upload Artifact v7.0.2](https://github.com/actions/upload-artifact/releases/tag/v7.0.2) · [Download Artifact v8.0.2](https://github.com/actions/download-artifact/releases/tag/v8.0.2)
