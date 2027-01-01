"""Gives each scan step bad code and expects it to fail.

A scan that passes everything looks the same as a scan that works, until you hand it
something bad. The bad code is written to a temp folder while the test runs, so it never
sits in the repo where other scanners would report it.

Needs terraform and tflint installed. Bandit and Checkov are installed by the workflows' own steps.
"""

import shutil
from pathlib import Path

import pytest

from workflows import run_step

FIXTURES = Path(__file__).parent.parent / "fixtures"

OPEN_STORAGE = """
variable "min_tls" {
  type    = string
  default = "TLS1_2"
}

resource "azurerm_storage_account" "bad" {
  name                     = "badexample"
  resource_group_name      = "rg"
  location                 = "eastus"
  account_tier             = "Standard"
  account_replication_type = "LRS"
  min_tls_version          = var.min_tls
  public_network_access_enabled = true
}
"""


@pytest.fixture(scope="session")
def temp(tmp_path_factory):
    """Stands in for RUNNER_TEMP, with the scanners installed by the workflows' own steps."""
    folder = tmp_path_factory.mktemp("runner")
    for workflow, job, step in [
        ("python-sast.yml", "bandit", "Install Bandit"),
        ("terraform-scan.yml", "scan", "Install Checkov"),
    ]:
        installed = run_step(workflow, job, step, folder, folder)
        assert installed.returncode == 0, installed.stderr
    return folder


@pytest.fixture
def terraform(tmp_path):
    """A copy of the clean Terraform folder that a test can break."""
    shutil.copytree(FIXTURES / "terraform", tmp_path, dirs_exist_ok=True)
    shutil.copy(FIXTURES / "tflint.hcl", tmp_path)
    return tmp_path


def bandit(folder, temp, **inputs):
    return run_step("python-sast.yml", "bandit", "Bandit", folder, temp, **inputs)


def scan(step, folder, temp, **inputs):
    return run_step("terraform-scan.yml", "scan", step, folder, temp, **inputs)


def test_bandit_fails_on_shell_injection(tmp_path, temp):
    (tmp_path / "bad.py").write_text(
        "import subprocess\n\n\ndef run(name):\n    subprocess.run('ls ' + name, shell=True)\n"
    )
    result = bandit(tmp_path, temp)
    assert result.returncode != 0
    assert "B602" in result.stdout


def test_bandit_lets_low_severity_through(tmp_path, temp):
    # -ll means medium and up. An assert is a low finding, so it must not block anyone.
    (tmp_path / "low.py").write_text("assert True\n")
    assert bandit(tmp_path, temp).returncode == 0


def test_source_dir_cannot_run_commands(tmp_path, temp):
    bandit(tmp_path, temp, source_dir='."; touch hacked; "$(touch hacked)')
    assert not (tmp_path / "hacked").exists()


@pytest.mark.parametrize(
    "step, inputs",
    [
        ("Terraform fmt", {}),
        ("Terraform validate", {}),
        ("tflint", {"tflint_config": "tflint.hcl"}),
        ("Checkov", {}),
    ],
)
def test_clean_terraform_passes_every_step(terraform, temp, step, inputs):
    # The control: without it, a step that always fails would pass all the tests below.
    result = scan(step, terraform, temp, **inputs)
    assert result.returncode == 0, result.stdout + result.stderr


def test_fmt_fails_on_messy_formatting(terraform, temp):
    (terraform / "bad.tf").write_text('locals {\n      a = "x"\n  }\n')
    result = scan("Terraform fmt", terraform, temp)
    assert result.returncode != 0
    assert "bad.tf" in result.stdout


def test_validate_fails_on_a_missing_reference(terraform, temp):
    (terraform / "bad.tf").write_text('output "x" {\n  value = local.missing\n}\n')
    result = scan("Terraform validate", terraform, temp)
    assert result.returncode != 0
    assert "undeclared local value" in result.stderr


def test_tflint_fails_on_an_unused_variable(terraform, temp):
    (terraform / "bad.tf").write_text('variable "unused" {\n  type = string\n}\n')
    result = scan("tflint", terraform, temp, tflint_config="tflint.hcl")
    assert result.returncode != 0
    assert "terraform_unused_declarations" in result.stdout


def test_checkov_fails_on_open_storage(terraform, temp):
    (terraform / "bad.tf").write_text(OPEN_STORAGE)
    result = scan("Checkov", terraform, temp)
    assert result.returncode != 0
    assert "CKV_AZURE_59" in result.stdout  # public network access


def test_checkov_reads_the_var_file(terraform, temp):
    # Old TLS comes only from the tfvars file, so it's found only if var_file really works.
    (terraform / "bad.tf").write_text(OPEN_STORAGE)
    (terraform / "old.tfvars").write_text('min_tls = "TLS1_0"\n')
    without = scan("Checkov", terraform, temp)
    with_file = scan("Checkov", terraform, temp, var_file="old.tfvars")
    assert "CKV_AZURE_44" not in without.stdout
    assert "CKV_AZURE_44" in with_file.stdout
