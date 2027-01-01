# devsecops-workflows
Repo of my devsecops pipeline so I can use it as a reusable workflow.

## How it's tested

Every pull request runs `self-check.yml`, which checks three things:

- **The files are valid and safe.** actionlint, Gitleaks, and the rules in `tests/rules`: actions pinned to a commit, read-only permissions, no inputs pasted into scripts.
- **Clean code passes.** The Python and Terraform workflows run on the clean examples in `tests/fixtures`.
- **Bad code fails.** `tests/scans` takes each scan step out of the workflow file, runs it on bad code and expects it to fail.

Gitleaks has no bad-code test yet, because it runs as an action and not as a script.

Run the tests yourself (the second command needs `terraform` and `tflint`):

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m pytest tests/scans
```
