# DevOps Automation

GitHub Actions workflows for [DriveDesk](https://github.com/chandanKumar-k/DriveDesk) and [LastSeat](https://github.com/chandanKumar-k/LastSeat). Each workflow tests the backend against PostgreSQL, builds the frontend, then starts an unpacked release and checks its API and web assets.

[Download the ZIP](DevOps-Automation.zip) · [Read the guide](DEVOPS_GUIDE.md) · [Review the patches](patches/)

## Explore the changes

| Project | Proposed code | Verification | Staging |
| --- | --- | --- | --- |
| DriveDesk | [Files](proposed/DriveDesk/) | [Workflow](proposed/DriveDesk/.github/workflows/ci.yml) | [Setup and rollback](proposed/DriveDesk/docs/CI-CD.md) |
| LastSeat | [Files](proposed/LastSeat/) | [Workflow](proposed/LastSeat/.github/workflows/ci.yml) | [Setup and rollback](proposed/LastSeat/docs/CI-CD.md) |

The workflows live under `proposed/` so they stay inactive in this repository. The guide records the local tests and original application revisions at the time of review. No GitHub Actions run or cloud deployment is implied by those results.

## Review locally

1. Extract the ZIP or clone this repository and open it in VS Code.
2. Start with the [change summaries](summary/). The proposed folders contain only added and modified files. Run the applications from complete project checkouts.
3. Check each patch against a clean copy of the matching application at the revision listed in the guide. DriveDesk has one patch. For LastSeat, apply the restoration patch before the automation patch.

For example, if a clean DriveDesk checkout and this repository are sibling folders, run the following from the parent folder in PowerShell.

```powershell
git -C DriveDesk apply --check ../DevOps-Automation/patches/DriveDesk-01-actions.patch
```

This checks whether the patch applies without changing your files. The deployment jobs require a separate staging environment and explicit activation.
