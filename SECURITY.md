# Security and private projects

Use [GitHub private vulnerability reporting](https://github.com/Pushyanth02/Voxel-Studio/security/advisories/new) if enabled. Otherwise contact the repository owner privately. Include the build, operating system, affected command and a minimal sanitized reproduction. Keep credentials and sensitive project files out of issues and pull requests.

Use trusted sources for native code and verify release checksums before extracting. A receipt detects changed bytes within a trusted installation. It cannot establish the identity of an unknown distributor. Project locks coordinate local writers and do not create a sandbox. Run untrusted projects in isolated environments with no secrets.

Keep voice recordings, job stores and export folders private unless distribution is authorized. Revoke any exposed token immediately. CI uses read-only access for tests. Only the manually invoked release job requests write access.
