"""Osprey Lane Press, a small book publisher: the team in the Notion connection film.

Nothing is connected, in the take or after it. This machine has no Notion account, and Notion's
hosts are not reachable from it, so the film stops where the product hands over to Notion: the
Connections page's own Notion card, its Connect panel, Start authorization, and the panel's
"Waiting for you to approve in the browser" state with the link to Notion's consent page. The card
reads Not connected throughout, and no Notion data is shown.

The client ID and secret typed into the panel are placeholders (``flow-notion.mjs``); a real public
Notion integration's pair goes there. The product builds the authorization link from them without
calling Notion, which is why the waiting state is the real one.
"""

TEAM = {
    "default_agent": "tamsin",
    "agents": [
        {
            "name": "tamsin",
            "emoji": "📚",
            "description": "Keeps the production schedule and the editorial notes for each title.",
            "title": "Editorial Desk",
            "manager": None,
            "reports": ["ives"],
        },
        {
            "name": "ives",
            "emoji": "🖋️",
            "description": "Proofs, corrections and the style sheet.",
            "title": "Copy Desk",
            "manager": "tamsin",
        },
    ],
    "files": {
        "tamsin": {"AGENTS.md": "# tamsin\n\nEditorial desk at Osprey Lane Press.\n"},
        "ives": {"AGENTS.md": "# ives\n\nCopy desk at Osprey Lane Press.\n"},
    },
    "turns": {},
}
