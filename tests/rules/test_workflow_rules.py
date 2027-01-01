"""Rules every workflow here must follow. Other repos run these files, so a slip spreads."""

import re

import pytest

from workflows import WORKFLOWS, declared_inputs, load

ALL = sorted(path.name for path in WORKFLOWS.glob("*.yml"))
SHARED = [name for name in ALL if "workflow_call" in load(name)["on"]]


def jobs(name):
    return load(name)["jobs"].values()


def steps(name):
    return [step for job in jobs(name) for step in job.get("steps", [])]


def test_the_shared_workflows_are_found():
    assert SHARED == ["python-sast.yml", "secrets-scan.yml", "terraform-scan.yml"]


@pytest.mark.parametrize("name", ALL)
def test_actions_are_pinned_to_a_commit(name):
    # A tag can be moved to different code later. A commit SHA can't.
    for line in (WORKFLOWS / name).read_text().splitlines():
        uses = re.match(r"\s*(?:- )?uses:\s*(.+)", line)
        if uses and not uses.group(1).startswith("./"):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+", uses.group(1)), line


@pytest.mark.parametrize("name", ALL)
def test_permissions_are_read_only(name):
    workflow = load(name)
    assert workflow.get("permissions"), "set permissions, or the repo's default applies"
    blocks = [workflow["permissions"]] + [job["permissions"] for job in jobs(name) if "permissions" in job]
    for block in blocks:
        assert set(block.values()) == {"read"}


@pytest.mark.parametrize("name", ALL)
def test_scripts_never_paste_in_expressions(name):
    # ${{ }} inside a script is filled in before bash runs, so its value can become code.
    # Values go in through env instead.
    for step in steps(name):
        assert "${{" not in step.get("run", ""), step["name"]


@pytest.mark.parametrize(
    "name, input_name",
    [
        pytest.param(
            name,
            input_name,
            marks=pytest.mark.xfail(strict=True, reason="known bug: python_version is accepted but ignored")
            if (name, input_name) == ("python-sast.yml", "python_version")
            else (),
        )
        for name in SHARED
        for input_name in declared_inputs(load(name))
    ],
)
def test_every_input_does_something(name, input_name):
    assert f"inputs.{input_name}" in str(load(name)["jobs"])


def test_gitleaks_reads_all_history_and_never_uploads_what_it_finds():
    checkout, gitleaks = steps("secrets-scan.yml")
    assert checkout["with"]["fetch-depth"] == 0
    assert gitleaks["env"]["GITLEAKS_ENABLE_UPLOAD_ARTIFACT"] == "false"
    assert gitleaks["env"]["GITLEAKS_ENABLE_COMMENTS"] == "false"
