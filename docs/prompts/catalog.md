# Prompt catalog

The MCP prompt list and `list_available_prompts` share the same versioned
registry. Filter by category, entity type, or purpose and use
`get_prompt_template` to retrieve the full entry. The catalog contains prompts
for writing and refining backlog items, planning, QA, and technical review.

Use `write_user_story` to establish framing and try `prepare_user_story` to
produce a structured draft, then pass that draft to `validate_user_story` before
requesting confirmation. Use `get_task_template` and `get_issue_template` to
draft verifiable tasks and reproducible issues. The prompt and template tools
operate without writing to Taiga. Prompts clearly delimit source material so
the client can treat Taiga text as data.
