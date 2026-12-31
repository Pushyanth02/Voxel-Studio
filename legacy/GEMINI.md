# Voxel Studio 5.0

For 5.0 use [the production guide](docs/PRODUCTION.md). The board command exports an editable beat board and script JSON. Checkpoint before manual edits. Apply and rollback require the current --expect digest. Use produce --profile adaptive for resource-aware drafts. For multi-aspect releases use produce without a profile, read each variant's next_action, and stop for an actual human decision at both review stages. The legacy run sequence is separate.

See [START_HERE.md](START_HERE.md) for extraction checks, resource limits and resumable drafts.

Read [AGENT_WORKFLOW.md](AGENT_WORKFLOW.md) in this directory before working on a project. Use the portable agent.py interface. Check the source digest on handoff, inspect findings and preserve review decisions. The shared guide contains the complete commands and exit codes.
