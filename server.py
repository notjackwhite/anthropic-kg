#!/usr/bin/env python3
"""
FastMCP server exposing the anthropic_resources knowledge graph to Claude Code.
"""

import json
from pathlib import Path
from fastmcp import FastMCP

BASE = Path(__file__).parent
mcp = FastMCP("anthropic-kg")

_cache: dict = {}


def _load():
    if not _cache:
        _cache["nodes"] = json.loads((BASE / "nodes.json").read_text())
        _cache["edges"] = json.loads((BASE / "edges.json").read_text())
    return _cache["nodes"], _cache["edges"]


@mcp.tool()
def search_kg(query: str, top_k: int = 8) -> list[dict]:
    """
    Search the anthropic_resources knowledge graph by keyword.
    Returns nodes whose id, label, or section match the query.
    Use this to find relevant docs, capabilities, cookbooks, or repos.
    """
    nodes, _ = _load()
    q = query.lower()
    scored = []
    for node in nodes:
        score = 0
        label = node.get("label", "").lower()
        nid = node.get("id", "").lower()
        section = node.get("section", "").lower()
        if q in label:
            score += 3
        if q in nid:
            score += 2
        if q in section:
            score += 1
        for word in q.split():
            if word in label or word in nid:
                score += 1
        if score > 0:
            scored.append({**node, "_score": score})
    scored.sort(key=lambda x: x["_score"], reverse=True)
    return [
        {k: v for k, v in n.items() if k != "_score"}
        for n in scored[:top_k]
    ]


def _extract_text(p: Path) -> str | None:
    """Return searchable text from .md, .txt, or .ipynb files; None for others."""
    if p.suffix == ".ipynb":
        try:
            import json as _json
            nb = _json.loads(p.read_text(errors="ignore"))
            return "\n".join(
                "".join(cell["source"])
                for cell in nb.get("cells", [])
                if cell.get("cell_type") in ("markdown", "code")
            )
        except (json.JSONDecodeError, OSError, KeyError):
            return None
    if p.suffix in (".md", ".txt"):
        try:
            return p.read_text(errors="ignore")
        except OSError:
            return None
    return None


def _search_path(p: Path, q: str) -> str | None:
    """Return a snippet if q appears in the file, else None."""
    if p.is_dir():
        for name in ("notes.txt", "SKILL.md"):
            candidate = p / name
            if candidate.exists():
                p = candidate
                break
        else:
            return None
    text = _extract_text(p)
    if not text:
        return None
    idx = text.lower().find(q)
    if idx == -1:
        return None
    start = max(0, idx - 100)
    end = min(len(text), idx + 200)
    return text[start:end].replace("\n", " ").strip()


@mcp.tool()
def search_content(query: str, top_k: int = 5) -> list[dict]:
    """
    Full-text search across the actual content of nodes (.md, .txt, and .ipynb files).
    Covers Academy notes, cookbook notebooks, and doc pages.
    More thorough than search_kg — use when keyword search returns no useful results.
    Returns matching nodes with a snippet of the matching text.
    """
    nodes, _ = _load()
    q = query.lower()
    results = []
    for node in nodes:
        path = node.get("local_path", "")
        if not path:
            continue
        p = Path(path)
        if not p.exists():
            continue
        snippet = _search_path(p, q)
        if snippet is None:
            continue
        results.append({**node, "snippet": f"...{snippet}..."})
        if len(results) >= top_k:
            break
    return results


@mcp.tool()
def read_resource(node_id: str) -> dict:
    """
    Read the full content of a Resource node (its content.md file).
    Use after search_kg or get_neighbors to read the actual documentation.
    Returns the text content, or an error if the node has no local file.
    """
    nodes, _ = _load()
    node_map = {n["id"]: n for n in nodes}
    node = node_map.get(node_id)
    if not node:
        return {"error": f"node '{node_id}' not found"}
    path = node.get("local_path", "")
    if not path:
        return {"error": f"node '{node_id}' has no local_path", "node": node}
    p = Path(path)
    if not p.exists():
        return {"error": f"file not found: {path}", "node": node}
    if p.is_dir():
        files = list(p.iterdir())
        return {"node": node, "is_directory": True, "contents": [f.name for f in files[:50]]}
    try:
        text = p.read_text(errors="ignore")
        return {"node": node, "content": text}
    except OSError as e:
        return {"error": str(e), "node": node}


@mcp.tool()
def get_neighbors(node_id: str) -> dict:
    """
    Get all nodes connected to a given node_id, with their relationship type.
    Use after search_kg to explore what's related to a capability or resource.
    """
    nodes, edges = _load()
    node_map = {n["id"]: n for n in nodes}

    if node_id not in node_map:
        return {"error": f"node '{node_id}' not found", "available_ids": [n["id"] for n in nodes[:20]]}

    neighbors = []
    for edge in edges:
        if edge["from"] == node_id:
            neighbor = node_map.get(edge["to"])
            if neighbor:
                neighbors.append({"predicate": edge["predicate"], "direction": "outgoing", **neighbor})
        elif edge["to"] == node_id:
            neighbor = node_map.get(edge["from"])
            if neighbor:
                neighbors.append({"predicate": edge["predicate"], "direction": "incoming", **neighbor})

    return {
        "node": node_map[node_id],
        "neighbor_count": len(neighbors),
        "neighbors": neighbors,
    }


@mcp.tool()
def list_capabilities() -> list[dict]:
    """
    List all Capability nodes (top-level topics like tool-use, prompt-caching, etc).
    Good starting point to explore what the knowledge graph covers.
    """
    nodes, _ = _load()
    caps = [n for n in nodes if n["type"] == "Capability"]
    return sorted(caps, key=lambda x: (x.get("section", ""), x["label"]))


@mcp.tool()
def get_node(node_id: str) -> dict:
    """
    Get full details for a specific node by its id.
    """
    nodes, _ = _load()
    node_map = {n["id"]: n for n in nodes}
    return node_map.get(node_id, {"error": f"node '{node_id}' not found"})


@mcp.tool()
def status() -> dict:
    """
    Health check — returns node count, edge count, and when the graph was last built.
    Call this first in a new session to verify the knowledge graph is loaded.
    """
    nodes, edges = _load()
    type_counts: dict = {}
    for n in nodes:
        t = n["type"]
        type_counts[t] = type_counts.get(t, 0) + 1
    built_at = None
    ts_file = BASE / "built_at.txt"
    if ts_file.exists():
        built_at = ts_file.read_text().strip()
    return {
        "node_count": len(nodes),
        "edge_count": len(edges),
        "node_types": type_counts,
        "built_at": built_at,
    }


if __name__ == "__main__":
    mcp.run()
