# Challenges Log

## Terraform Docker Provider Issue

**Date:** 2026-11-29
**Task:** Terraform with kreuzwerker/docker provider
**Issue:** The kreuzwerker/docker provider binary fails to initialize on this system with error:
```
Failed to load plugin schemas: Could not load the schema for provider registry.terraform.io/kreuzwerker/docker: failed to instantiate provider "registry.terraform.io/kreuzwerker/docker" to obtain schema: Unrecognized remote plugin message: Failed to read any lines from plugin's stdout
```

**Attempted Versions:**
- 3.9.0 (latest)
- 3.6.0
- 3.0.1
- 2.25.0
- 2.23.0
- 2.16.0
- 2.2.0 (not found)
- 2.4.0 (not found)

**Root Cause:** The provider binary appears to have compatibility issues with this Linux distribution (likely glibc or architecture mismatch). The binary hangs when executed directly.

**Workaround Attempted:** Multiple version attempts, all failed with same error.

**Impact:** Cannot run `terraform plan` or `terraform apply` with Docker provider.

**Status:** Documented, moving to Ansible tasks. May need to use alternative approach (e.g., shell provisioner, local-exec, or different provider).