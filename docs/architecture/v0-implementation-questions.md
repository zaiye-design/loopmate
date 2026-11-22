> Historical infrastructure-phase notes. Authentication, projects, tasks, events and workspace isolation are now resolved in ../phase-one-review.md and ../phase-one-delivery.md. Remaining goals/artifacts/dependencies decisions are deferred.

# V0 implementation boundaries

Original design documents are unchanged. This migration implements profiles, workspaces, workspace_members and source_items exactly with their documented fields. Foreign keys for user references target profiles; authentication remains unimplemented and no business write endpoints are exposed. Composite membership primary key enforces the documented uniqueness. Timestamps must be supplied explicitly; no timezone or identity defaults are guessed.

Pending decisions before further migrations:
- projects/goals/artifacts: field types, nullability, allowed states, and lifecycle defaults are unspecified.
- tasks: project_id references the unresolved projects table, so tasks and task_dependencies are deferred together.
- task_events: old_value/new_value types and nullable fields are unspecified; workspace_id is required by the general rule but absent from its field list.
- Association tables similarly omit workspace_id despite the general rule. Decide direct workspace columns versus transitive isolation, including cross-workspace foreign key enforcement.
- profiles are global identities; authentication provider and ownership enforcement remain to be specified.
- No business authorization, task cycle detection or CRUD is claimed in this infrastructure phase.
