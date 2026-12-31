# Release operations

The [CI workflow](../.github/workflows/ci.yml) exercises the v1 and legacy suites separately on Linux with Python 3.12. It also unpacks the runtime and imports and plans Passage under Python 3.10 with third-party imports disabled. The [draft workflow](../.github/workflows/release.yml) reuses these gates.

## Prepare the tag

1. Review the change log, agent instructions and license or permission records for all assets. Check the runtime allowlist and run the commands in [CONTRIBUTING.md](../CONTRIBUTING.md).
2. Verify a fresh scout and a paused and resumed render from the checked-out release source. Check framing, sound and captions manually.
3. After main passes CI, create a new milestone tag on the reviewed commit. Use a unique numeric name such as `m8.6`. Push only that tag. Never move published tags.
4. Dispatch the workflow on that tag with `gh workflow run release.yml --ref m8.6`, substituting the new tag. It validates the reference, reruns CI and creates a draft containing runtime, workspace, development and SHA256SUMS assets. An existing release must be reviewed manually.
5. Download the draft into a clean folder and run `sha256sum -c SHA256SUMS`. Review the release notes and sample files. Publish the approved draft and select it as latest. Update the download links on main after publication.

## Historical builds

The pre-maintenance tags point to the original local milestones. The Phase 8 source archive follows the camera and cache optimizations, while m8.5 includes the maintenance refactor and repository setup. The original maintenance development ZIP is from efc3fe8. GitHub’s generated source archive includes the later documentation and automation. The runtime packager maps GUIDE.md to README.md so the offline manual stays available without the repository animation.
