"""Reads the workflow files, and runs their steps the way GitHub would.

The tests run the script text straight out of the shared workflows. Nothing is copied
here, so changing a workflow changes what gets tested.
"""

import os
import re
import subprocess
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"
INPUT = re.compile(r"\$\{\{\s*inputs\.(\w+)\s*\}\}")


def load(name):
    workflow = yaml.safe_load((WORKFLOWS / name).read_text())
    workflow["on"] = workflow.pop(True)  # YAML reads the word "on" as true
    return workflow


def declared_inputs(workflow):
    return (workflow["on"]["workflow_call"] or {}).get("inputs", {})


def run_step(workflow_name, job, step_name, cwd, temp, **inputs):
    """Run one step's script in cwd and return the finished process."""
    workflow = load(workflow_name)
    step = next(s for s in workflow["jobs"][job]["steps"] if s.get("name") == step_name)
    declared = declared_inputs(workflow)
    values = {name: spec.get("default", "") for name, spec in declared.items()}
    assert inputs.keys() <= values.keys(), "the test passes an input the workflow doesn't have"
    values.update(inputs)

    env = dict(os.environ, RUNNER_TEMP=str(temp), GITHUB_WORKSPACE=str(cwd), CHECKPOINT_DISABLE="1")
    for key, value in step.get("env", {}).items():
        if "github.token" in value:
            continue  # keeps whatever GITHUB_TOKEN the test run already has
        env[key] = INPUT.sub(lambda match: str(values[match.group(1)]), value)

    # the same flags GitHub uses when a step doesn't name a shell
    return subprocess.run(
        ["bash", "-e", "-c", step["run"]], cwd=cwd, env=env, capture_output=True, text=True, timeout=300
    )
