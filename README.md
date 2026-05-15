# anthropic-kg

A knowledge graph of Anthropic resources (API docs, cookbooks, Claude Code skills, Academy courses) exposed as a FastMCP server for use with Claude Code.

312 nodes, 726 edges, 7 MCP tools.

## Tools

| Tool | Description |
|------|-------------|
| `search_kg` | Keyword search across node id, label, and section |
| `search_content` | Full-text search inside .md, .txt, and .ipynb files |
| `read_resource` | Read the full content of a doc node |
| `get_neighbors` | Get all nodes connected to a given node |
| `list_capabilities` | List all top-level Capability nodes |
| `get_node` | Get full details for a node by id |
| `status` | Health check — node count, edge count, build timestamp |

## Quick start

```bash
git clone https://github.com/notjackwhite/anthropic-kg
cd anthropic-kg
pip install -r requirements.txt
python server.py
```

Then add to your Claude Code MCP config:

```json
{
  "mcpServers": {
    "anthropic-kg": {
      "type": "stdio",
      "command": "python",
      "args": ["/path/to/anthropic-kg/server.py"]
    }
  }
}
```

The included `nodes.json` and `edges.json` are ready to use. To rebuild the graph from your own scraped docs, see [Rebuilding the graph](#rebuilding-the-graph) below.

## Graph structure

Nodes have a `type` field:

- `Capability` — top-level topics (tool-use, prompt-caching, computer-use, etc.)
- `Resource` — individual doc pages, cookbook notebooks, or Academy notes
- `Repo` — GitHub repositories referenced in docs
- `Course`, `Tutorial`, `Skill`, `Pattern` — structured learning content

Edges capture relationships: `covers`, `requires`, `references`, `extends`, `part_of`, etc.

## Rebuilding the graph

`build_kg_v2.py` expects your docs in the parent directory of this repo:

```
parent-dir/
  anthropic_resources/   ← scraped docs go here
    api_docs/
    claude_cookbooks/
    ...
  anthropic-kg/          ← this repo
    build_kg_v2.py
    server.py
    ...
```

Run from inside the repo:

```bash
python build_kg_v2.py
```

Outputs `nodes.json` and `edges.json` in the same directory.
