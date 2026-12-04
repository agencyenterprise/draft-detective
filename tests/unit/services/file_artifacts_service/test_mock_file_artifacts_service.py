"""The mock mounts the skills the way the real service does.

Importing a skill's script leaves bytecode under ``skills/``; the mock read every
file there as text, so a test that ran after any skill script import crashed on a
``.pyc`` file.
"""

import pytest

from lib.skills import load_skill_script, skill_backend_files
from tests.unit.services.file_artifacts_service.mock_file_artifacts_service import (
    MockFileArtifactsService,
)


@pytest.mark.asyncio
async def test_skills_mount_matches_the_real_service_after_a_script_import() -> None:
    load_skill_script("abbreviation-scan", "build_issues.py")

    tree = await MockFileArtifactsService().get_deepagent_backend_files()

    mounted = {p: d["content"] for p, d in tree.items() if p.startswith("/skills/")}
    expected = {p: d["content"] for p, d in skill_backend_files().items()}
    assert mounted == expected
