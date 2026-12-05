# Workflow approvals

Use a workflow tool for an epic with stories, a story with tasks, a reproducible
bug report, or assigning a set of stories to a sprint.

1. Call the workflow with `dry_run=true` to preview the resulting steps.
2. Confirm the scope with the user and repeat with `dry_run=false` to save a plan.
3. Open the approval URL in a browser. Review the exact actions and approve.
4. Call `execute_workflow_plan` with the approved plan ID.
5. Review completed steps and errors. Taiga processes steps as separate API
   requests, so a plan can partially succeed.

An approval applies to the actor, plan and payload stored when the link was
created. The plan can be executed once and expires if it is left idle.
