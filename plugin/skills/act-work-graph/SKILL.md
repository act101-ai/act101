---
name: act-work-graph
description: Use for act101 work graphs that use backlog rows or a findings inbox. Runs the shared work graph with act101's full machinery.
---

# act101 work graph

For an act101 graph with backlog rows or a findings inbox, use
`python3 ${CLAUDE_PLUGIN_ROOT}/skills/work-graph/scripts/work_graph.py`
for every work-graph command. The shared script loads act101's extension from
`plugin/extensions/work_graph_full.py`.

Follow the shared work-graph skill and the additional rules in
`references/full-machinery.md` in this skill.
