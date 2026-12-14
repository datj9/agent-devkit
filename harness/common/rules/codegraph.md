# CodeGraph First

If the repo has a `.codegraph/` index and the `codegraph_*` MCP tools are available,
prefer them over grep/Glob/Read loops for **structural** questions. CodeGraph is a
tree-sitter AST knowledge graph of every symbol, edge, and file — reads are
sub-millisecond and return information text search cannot.

## Tool selection

| Question | Tool | Don't |
|---|---|---|
| "Where is X defined?" | `codegraph_search` | grep for the name |
| "Focused context for a task/area" | `codegraph_context` | chain search + node |
| "Source of several related symbols" | `codegraph_explore` (one capped call) | loop `codegraph_node` / many Reads |
| "What calls X?" / "What does X call?" | `codegraph_callers` / `codegraph_callees` | grep call sites |
| "What breaks if I change X?" | `codegraph_impact` | manual tracing |
| "How does A reach B?" | `codegraph_trace` | hop-by-hop file reads |
| "What files under path/?" | `codegraph_files` | ls/Glob |
| Literal strings, comments, log lines, markdown | grep/Read | codegraph |

## Rules

- **Consult before writing or editing code**, not during — build context up front
  with `codegraph_context`, then ONE `codegraph_explore` for source.
- **Trust results.** They come from a full AST parse — never re-verify with grep.
- **Index lags writes ~1s** (file-watcher debounce). Don't re-query right after
  editing a file in the same turn.
- **Health check**: `codegraph_status` shows index size and freshness.
- **No index?** The MCP server returns "not initialized" — suggest the user run
  `codegraph init -i` once, then proceed. Fall back to grep/Read until indexed.
