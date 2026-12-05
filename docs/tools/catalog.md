# Tool catalog

Ask your MCP client for `tools/list` to see the complete set with current
schemas, descriptions, and read/write annotations.

| Area | Starting tools |
| --- | --- |
| Account | `get_current_user`, `get_taiga_connection_status`, `get_account_linking_instructions` |
| Projects | `list_projects`, `get_project_by_slug`, `get_project_configuration`, `get_project_backlog` |
| Discovery | `find_project_member`, `get_available_project_values`, `search_project_items`, `get_item_history` |
| Stories | `list_user_stories`, `get_user_story_by_ref`, `create_user_story`, `update_user_story` |
| Epics | `list_epics`, `get_epic_user_stories`, `link_user_story_to_epic` |
| Work items | `list_tasks`, `list_issues`, `list_sprints` |
| Drafting | `get_user_story_template`, `prepare_user_story`, `validate_user_story` |

Resolve the internal IDs and current version before editing. Use
`find_project_member` for the assignee's `user_id` and
`get_available_project_values` for computable role IDs and project point options.
A story can include tags, a primary assignee, additional assignees, point
options, and an initial comment. Confirm those values before the write.

Link an existing story to an epic with both internal IDs. If you start with a
visible story number, first resolve it in its project with `get_user_story_by_ref`.
