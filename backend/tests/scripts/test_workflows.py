"""The scheduled workflows: what each must hold (spec 5.5).

They are read as YAML; nothing is run, and no workflow is started.
"""

import os
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"

# The job each workflow calls, its schedule in UTC, and its concurrency group.
SCHEDULED = {
    "sync.yml": ("Scheduled sync", "sync", "17 */3 * * *", "scheduled-sync"),
    # Ten minutes after the 09:17 sync, while the service is still awake (a
    # ruling of step 14 of stage 2).
    "publish.yml": ("Scheduled publish", "publish", "27 9 * * *", "scheduled-publish"),
}


def read(name: str) -> tuple[str, dict[Any, Any]]:
    path = WORKFLOWS / name
    if not path.is_file():
        # A container that mounts only the backend has no workflows. CI checks
        # out the whole repository, so there it is an error.
        if os.environ.get("CI") or WORKFLOWS.is_dir():
            pytest.fail(f"The workflow is missing: {path}")
        pytest.skip("the workflows are not here")
    source = path.read_text()
    loaded: dict[Any, Any] = yaml.safe_load(source)
    return source, loaded


def the_only_job(workflow: dict[Any, Any]) -> dict[str, Any]:
    (job,) = workflow["jobs"].values()
    found: dict[str, Any] = job
    return found


@pytest.mark.parametrize("name", list(SCHEDULED))
def test_a_scheduled_workflow_calls_its_own_job_and_nothing_else(name: str) -> None:
    title, job_name, cron, group = SCHEDULED[name]
    source, workflow = read(name)
    # YAML 1.1 reads the key `on` as true.
    triggers: dict[str, Any] = workflow["on"] if "on" in workflow else workflow[True]

    assert workflow["name"] == title
    assert triggers["schedule"] == [{"cron": cron}]
    # It can be started by hand too.
    assert "workflow_dispatch" in triggers
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["concurrency"] == {"group": group, "cancel-in-progress": False}

    job = the_only_job(workflow)
    # A fork has neither the secrets nor the service.
    assert job["if"] == "github.repository == 'WillianVMR/my-friend-is-a-coach'"
    assert job["timeout-minutes"] == 12
    checkout, call = job["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"persist-credentials": False}
    assert call["run"] == f"bash .github/scripts/call-job.sh {job_name}"
    assert call["env"] == {
        "SERVICE_URL": "${{ secrets.SERVICE_URL }}",
        "JOB_SECRET": "${{ secrets.JOB_SECRET }}",
    }
    # No other secret is read anywhere in the file.
    assert set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", source)) == {
        "SERVICE_URL",
        "JOB_SECRET",
    }


def test_the_scheduled_workflows_differ_in_their_job_schedule_and_group_alone() -> None:
    sync = read("sync.yml")[1]
    publish = read("publish.yml")[1]

    assert sync["concurrency"]["group"] != publish["concurrency"]["group"]
    # The same checkout, at the same version.
    assert the_only_job(sync)["steps"][0] == the_only_job(publish)["steps"][0]
    assert the_only_job(sync)["runs-on"] == the_only_job(publish)["runs-on"] == "ubuntu-latest"
