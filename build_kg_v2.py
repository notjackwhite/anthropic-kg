#!/usr/bin/env python3
"""
Build a knowledge graph from ~/Desktop/anthropic_resources directory structure.
Outputs nodes.json and edges.json to the capability_graph/ directory.

v2 changes vs build_kg.py:
  - Fixed REPO_CAPABILITY_HINTS: replaced section-name strings with valid cap--* IDs
  - Fixed COOKBOOK_CAPABILITY_HINTS: same fix
  - Added edge logic for Course, Tutorial, Skill, and Pattern nodes (were previously orphaned)
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent.parent
OUT = BASE / "capability_graph"

SECTION_LABELS = {
    "agents-and-tools": "Agents & Tools",
    "build-with-claude": "Build with Claude",
    "manage-claude": "Manage Claude",
    "managed-agents": "Managed Agents",
    "get-started": "Get Started",
    "intro": "Intro",
    "test-and-evaluate": "Test & Evaluate",
}

REPO_CAPABILITY_HINTS = {
    # SDKs
    "anthropic-sdk-python": ["cap--overview"],
    "anthropic-sdk-typescript": ["cap--overview"],
    "anthropic-sdk-csharp": ["cap--overview"],
    "anthropic-sdk-go": ["cap--overview"],
    "anthropic-sdk-java": ["cap--overview"],
    "anthropic-sdk-php": ["cap--overview"],
    "anthropic-sdk-ruby": ["cap--overview"],
    "anthropic-tokenizer-typescript": ["cap--token-counting"],
    # Agent SDK
    "claude-agent-sdk-python": ["cap--multi-agent", "cap--agent-skills"],
    "claude-agent-sdk-typescript": ["cap--multi-agent", "cap--agent-skills"],
    "claude-agent-sdk-demos": ["cap--multi-agent"],
    # MCP
    "claude-ai-mcp": ["cap--mcp-connector", "cap--remote-mcp-servers"],
    "github-mcp-server": ["cap--mcp-connector"],
    # Claude Code
    "claude-code": ["cap--skills-guide"],
    "claude-code-action": ["cap--github"],
    "claude-code-base-action": ["cap--github"],
    "claude-code-monitoring-guide": ["cap--admin-api"],
    "claude-code-security-review": ["cap--strengthen-guardrails"],
    "claude-plugins-official": ["cap--skills-guide"],
    "knowledge-work-plugins": ["cap--skills-guide"],
    # Tools & retrieval
    "anthropic-tools": ["cap--tool-use"],
    "anthropic-retrieval-demo": ["cap--tool-use"],
    # Agent patterns
    "cwc-long-running-agents": ["cap--multi-agent"],
    "devcontainer-features": ["cap--environments"],
    "skills": ["cap--skills-guide"],
    # Evals & safety
    "evals": ["cap--strengthen-guardrails"],
    "political-neutrality-eval": ["cap--strengthen-guardrails"],
    # Learning & quickstarts
    "prompt-eng-interactive-tutorial": ["cap--overview"],
    "claude-quickstarts": ["cap--get-started"],
    "courses": ["cap--get-started"],
    "cwc-workshops": ["cap--get-started"],
    # Research papers
    "ConstitutionalHarmlessnessPaper": ["cap--intro"],
    "hh-rlhf": ["cap--intro"],
    "sleeper-agents-paper": ["cap--intro"],
    "toy-models-of-superposition": ["cap--intro"],
    "original_performance_takehome": ["cap--intro"],
    # Industry / misc
    "claude-cookbooks": ["cap--overview"],
    "claude-desktop-buddy": ["cap--overview"],
    "claude-for-legal": ["cap--overview"],
    "financial-services": ["cap--overview"],
    "healthcare": ["cap--overview"],
    "life-sciences": ["cap--overview"],
    "claudes-c-compiler": ["cap--overview"],
    "connect-rust": ["cap--overview"],
    "anthropic-cli": ["cap--get-started"],
    "PySvelte": ["cap--overview"],
    "buffa": ["cap--streaming"],
}

COOKBOOK_CAPABILITY_HINTS = {
    # v2: replaced "managed-agents" → "cap--multi-agent"
    #     replaced "build-with-claude" → "cap--overview"
    #     replaced "manage-claude" → "cap--admin-api"
    "tool-use": "cap--tool-use",
    "extended-thinking": "cap--extended-thinking",
    "multimodal": "cap--pdf-support",
    "patterns": "cap--multi-agent",
    "claude-agent-sdk": "cap--agent-skills",
    "coding": "cap--overview",
    "observability": "cap--admin-api",
    "managed-agents": "cap--multi-agent",
    "finetuning": "cap--overview",
    "capabilities": "cap--overview",
    "skills-notebooks": "cap--skills-guide",
}

# Default capability links for node types that have no explicit mapping
COURSE_DEFAULT_CAP = "cap--get-started"
TUTORIAL_DEFAULT_CAP = "cap--overview"
SKILL_DEFAULT_CAP = "cap--skills-guide"


def slugify(s):
    return re.sub(r"[^a-z0-9-]", "-", s.lower()).strip("-")


def parse_api_docs():
    nodes = []
    capability_ids = set()

    api_docs = BASE / "api_docs"
    for folder in sorted(api_docs.iterdir()):
        if not folder.is_dir():
            continue

        meta_file = folder / "meta.json"
        content_file = folder / "content.md"
        if not meta_file.exists():
            continue

        meta = json.loads(meta_file.read_text())
        folder_id = folder.name
        parts = folder_id.split("--")

        if len(parts) >= 2:
            cap_id = f"cap--{parts[1]}"
            section = parts[0]
        else:
            cap_id = f"cap--{parts[0]}"
            section = parts[0]

        if cap_id not in capability_ids:
            capability_ids.add(cap_id)
            cap_label = parts[1].replace("-", " ").title() if len(parts) >= 2 else parts[0].replace("-", " ").title()
            nodes.append({
                "id": cap_id,
                "type": "Capability",
                "label": cap_label,
                "section": SECTION_LABELS.get(section, section),
                "source": "api_docs",
            })

        nodes.append({
            "id": folder_id,
            "type": "Resource",
            "label": meta.get("title", folder_id),
            "local_path": str(content_file),
            "url": meta.get("url", ""),
            "capability": cap_id,
            "section": SECTION_LABELS.get(section, section),
            "source": "api_docs",
        })

    return nodes


def parse_cookbooks():
    nodes = []
    cookbooks = BASE / "claude_cookbooks"
    for cat in sorted(cookbooks.iterdir()):
        if not cat.is_dir() or cat.name in ("__pycache__",):
            continue
        node_id = f"cookbook--{cat.name}"
        linked_cap = COOKBOOK_CAPABILITY_HINTS.get(cat.name, "cap--overview")
        nodes.append({
            "id": node_id,
            "type": "Pattern",
            "label": f"Cookbook: {cat.name.replace('-', ' ').title()}",
            "local_path": str(cat),
            "linked_capability": linked_cap,
            "source": "cookbooks",
        })
    return nodes


def parse_repos():
    nodes = []
    repos_dir = BASE / "github_repos"
    for repo in sorted(repos_dir.iterdir()):
        if not repo.is_dir():
            continue
        node_id = f"repo--{repo.name}"
        nodes.append({
            "id": node_id,
            "type": "Repo",
            "label": repo.name,
            "local_path": str(repo),
            "linked_capabilities": REPO_CAPABILITY_HINTS.get(repo.name, []),
            "source": "github_repos",
        })
    return nodes


def parse_academy():
    nodes = []
    academy = BASE / "Anthropic Academy Notes"
    if academy.exists():
        for course in sorted(academy.iterdir()):
            if not course.is_dir():
                continue
            node_id = f"course--{slugify(course.name)}"
            nodes.append({
                "id": node_id,
                "type": "Course",
                "label": course.name,
                "local_path": str(course),
                "linked_capability": COURSE_DEFAULT_CAP,
                "source": "academy",
            })
    return nodes


def parse_skills():
    nodes = []
    skills_dir = BASE / "skills" / "skills"
    if not skills_dir.exists():
        return nodes
    for skill in sorted(skills_dir.iterdir()):
        if not skill.is_dir():
            continue
        node_id = f"skill--{skill.name}"
        nodes.append({
            "id": node_id,
            "type": "Skill",
            "label": f"Skill: {skill.name.replace('-', ' ').title()}",
            "local_path": str(skill),
            "linked_capability": SKILL_DEFAULT_CAP,
            "source": "skills",
        })
    return nodes


def parse_prompt_tutorial():
    nodes = []
    tutorial_dir = BASE / "prompt_tutorial"
    if not tutorial_dir.exists():
        return nodes
    for nb in sorted(tutorial_dir.glob("*.ipynb")):
        name = nb.stem
        node_id = f"tutorial--{re.sub(r'[^a-z0-9-]', '-', name.lower()).strip('-')}"
        nodes.append({
            "id": node_id,
            "type": "Tutorial",
            "label": name.replace("_", " ").replace("-", " "),
            "local_path": str(nb),
            "linked_capability": TUTORIAL_DEFAULT_CAP,
            "source": "prompt_tutorial",
        })
    return nodes


def parse_bedrock():
    nodes = []
    bedrock = BASE / "bedrock_docs"
    if bedrock.exists():
        for doc in sorted(bedrock.iterdir()):
            if doc.is_dir():
                node_id = f"bedrock--{doc.name}"
                nodes.append({
                    "id": node_id,
                    "type": "Resource",
                    "label": f"Bedrock: {doc.name.replace('-', ' ').title()}",
                    "local_path": str(doc),
                    "capability": "cap--claude-in-amazon-bedrock",
                    "source": "bedrock_docs",
                })
    return nodes


def build_edges(nodes):
    edges = []
    node_map = {n["id"]: n for n in nodes}

    # Resource → Capability (PART_OF)
    for node in nodes:
        if node["type"] == "Resource" and "capability" in node:
            cap_id = node["capability"]
            if cap_id in node_map:
                edges.append({"from": node["id"], "to": cap_id, "predicate": "PART_OF"})

    # Pattern (cookbook) → Capability (ILLUSTRATES)
    for node in nodes:
        if node["type"] == "Pattern":
            linked = node.get("linked_capability")
            if linked and linked in node_map:
                edges.append({"from": node["id"], "to": linked, "predicate": "ILLUSTRATES"})

    # Repo → Capability (IMPLEMENTS)
    for node in nodes:
        if node["type"] == "Repo":
            for cap_id in node.get("linked_capabilities", []):
                if cap_id in node_map:
                    edges.append({"from": node["id"], "to": cap_id, "predicate": "IMPLEMENTS"})

    # v2: Course → Capability (ILLUSTRATES)
    for node in nodes:
        if node["type"] == "Course":
            linked = node.get("linked_capability")
            if linked and linked in node_map:
                edges.append({"from": node["id"], "to": linked, "predicate": "ILLUSTRATES"})

    # v2: Tutorial → Capability (ILLUSTRATES)
    for node in nodes:
        if node["type"] == "Tutorial":
            linked = node.get("linked_capability")
            if linked and linked in node_map:
                edges.append({"from": node["id"], "to": linked, "predicate": "ILLUSTRATES"})

    # v2: Skill → Capability (IMPLEMENTS)
    for node in nodes:
        if node["type"] == "Skill":
            linked = node.get("linked_capability")
            if linked and linked in node_map:
                edges.append({"from": node["id"], "to": linked, "predicate": "IMPLEMENTS"})

    # Sibling edges: Resources sharing the same capability
    cap_to_resources = {}
    for node in nodes:
        if node["type"] == "Resource" and "capability" in node:
            cap = node["capability"]
            cap_to_resources.setdefault(cap, []).append(node["id"])

    for cap, resource_ids in cap_to_resources.items():
        for i, a in enumerate(resource_ids):
            for b in resource_ids[i + 1:]:
                edges.append({"from": a, "to": b, "predicate": "SIBLING"})

    return edges


def main():
    print("Building knowledge graph from anthropic_resources (v2)...")

    nodes = []
    nodes.extend(parse_api_docs())
    nodes.extend(parse_cookbooks())
    nodes.extend(parse_repos())
    nodes.extend(parse_academy())
    nodes.extend(parse_bedrock())
    nodes.extend(parse_skills())
    nodes.extend(parse_prompt_tutorial())

    edges = build_edges(nodes)

    OUT.mkdir(exist_ok=True)
    (OUT / "nodes.json").write_text(json.dumps(nodes, indent=2))
    (OUT / "edges.json").write_text(json.dumps(edges, indent=2))
    (OUT / "built_at.txt").write_text(datetime.now(timezone.utc).isoformat())

    type_counts = {}
    for n in nodes:
        type_counts[n["type"]] = type_counts.get(n["type"], 0) + 1

    pred_counts = {}
    for e in edges:
        pred_counts[e["predicate"]] = pred_counts.get(e["predicate"], 0) + 1

    print(f"\nNodes ({len(nodes)} total):")
    for t, c in sorted(type_counts.items()):
        print(f"  {t}: {c}")

    print(f"\nEdges ({len(edges)} total):")
    for p, c in sorted(pred_counts.items()):
        print(f"  {p}: {c}")

    # Orphan check
    node_ids_with_edges = set()
    for e in edges:
        node_ids_with_edges.add(e["from"])
        node_ids_with_edges.add(e["to"])
    orphans = [n for n in nodes if n["id"] not in node_ids_with_edges]
    if orphans:
        print(f"\nOrphaned nodes ({len(orphans)}):")
        for o in orphans:
            print(f"  [{o['type']}] {o['id']}")
    else:
        print("\nNo orphaned nodes.")

    print(f"\nOutput written to {OUT}/")


if __name__ == "__main__":
    main()
