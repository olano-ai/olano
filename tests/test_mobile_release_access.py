"""The app store workflows run for the repository owner only, and only by hand."""

from pathlib import Path

import pytest
import yaml

OWNER_ONLY = """contains(fromJSON('["cchacons", "olanoai"]'), github.triggering_actor)"""
WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


@pytest.mark.parametrize("name", ["mobile-testflight.yml", "mobile-play.yml"])
def test_store_workflow_is_owner_only(name: str) -> None:
    doc = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    # YAML 1.1 reads the bare key `on` as True.
    assert list(doc[True]) == ["workflow_dispatch"]
    for job in doc["jobs"].values():
        assert job["if"] == OWNER_ONLY
