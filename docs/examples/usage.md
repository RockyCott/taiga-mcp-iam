# Example conversations

> In the Sample Store project, show issue #12 and the last few comments.

Resolve the project using its slug or ID. Use `find_issue_by_reference` to get
the internal ID, then use `get_item_history` with the issue type and that ID.

> Draft a story so a warehouse operator can download the confirmed daily
> inventory report.

Use the user story template and collect confirmed requirements and acceptance
scenarios. Show the result of `prepare_user_story` and `validate_user_story`
before calling `create_user_story`.

> Associate story #42 with the Inventory Export epic in Sample Store.

Find the epic and resolve the story in the same project. After confirmation,
call `link_user_story_to_epic` with the two internal IDs.
