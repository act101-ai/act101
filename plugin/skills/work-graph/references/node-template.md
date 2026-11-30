# Node template

Copy the block to `docs/work/<program>/nodes/<id>.md`. The fields are in
`graph-format.md` §4.

```markdown
# <id> — <what can be demonstrated when the node is done>

**Spec:** design.md §<section>
**Files:** `<path>`, `<path>`
**Consumes:** `<name>` (<id of the node that produces it>)
**Produces:** `<name(params) -> return type>`
**Seams:** <the interface or entry point where a test drives the behaviour>
**Acceptance:** `<one command>` → <the result that means pass>
**Premises:** <premise>: <outcome> → <action>; <outcome> → <action>
```
