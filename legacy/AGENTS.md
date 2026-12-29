# Voxel Studio 5.0

For 5.0 use [the production guide](docs/PRODUCTION.md). The board command exports an editable beat board and script JSON. Checkpoint before manual edits. Apply and rollback require the current --expect digest. Use produce --profile adaptive for resource-aware drafts. For multi-aspect releases use produce without a profile, read each variant's next_action, and stop for an actual human decision at both review stages. The legacy run sequence is separate.

See [START_HERE.md](START_HERE.md) for extraction checks, resource limits and resumable drafts.

Start with [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md) for the same portable entry point, handoff digest, machine-readable results and review policy used by all workspaces.

Use [the project guide](.agents/skills/voxel-studio/SKILL.md) for production work and [WORKFLOW.md](WORKFLOW.md) for the exact CLI sequence. Keep each project self-contained. Scope feedback to its ID. The projects included here are technical examples. Never use a fixture's approval or source material as production input without a specific request.

Keep the source template independent from live projects. Test native and Python changes with the command in docs/VERIFICATION.md. Preserve verified releases when a new build fails. Exclude generated media, temporary files, binaries, logs, histories and approvals from workflow distribution.
