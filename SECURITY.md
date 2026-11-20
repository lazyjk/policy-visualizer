# Security and privacy

Policy Visualizer is a personal, open-source project, provided as-is. It's designed to run offline on your own machine against sensitive network policy exports. See [Your data and privacy](README.md#your-data-and-privacy) for what it does and doesn't do with your files.

## Reporting a problem

Please report anything that could expose data, for example:

- a secret (password, PSK, shared secret, key) shown in a diagram, the details panel or an export instead of `(hidden)`
- the app making a network connection to anything other than itself
- uploaded data being written somewhere and not cleaned up

Use **GitHub's private vulnerability reporting** (the repository's **Security** tab, then **Report a vulnerability**) so the details aren't public. If that isn't available, open a regular issue that only says you have a privacy or security report, without details, and you'll be contacted.

## Please don't

- Attach real policy exports, DB backups, diagrams or logs from a real network to issues or reports.
- Include secrets, customer names, hostnames or IP addresses.

Describe the problem in general terms instead, and if it helps, attach the app's **Coverage report**: it contains only anonymous counts.
