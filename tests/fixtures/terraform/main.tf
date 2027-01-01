# Clean on purpose. Every step of the Terraform scan must pass this folder.
# terraform_data is built into Terraform, so nothing has to be downloaded.
terraform {
  required_version = ">= 1.9.0"
}

variable "name" {
  description = "any text"
  type        = string
  default     = "clean"
}

resource "terraform_data" "example" {
  input = var.name
}
