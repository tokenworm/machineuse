# Security Policy

## Supported versions

Security fixes are applied to the latest release of machineuse and to the `main` branch. Older releases do not receive security updates, so please upgrade before reporting an issue that may already be fixed.

## Scope

The following areas are in scope for security reports:

- Container isolation
- Instance keys and sessions
- The control-plane API
- Snapshots

## Reporting a vulnerability

Please do not report security vulnerabilities through public GitHub issues.

A private reporting channel still needs to be confirmed by the maintainer, so this policy does not name one yet. The acknowledgement timeframe also still needs to be confirmed by the maintainer.

A useful report includes:

- A description of the vulnerability and its impact
- The machineuse version or commit affected, and which component is involved (API, CLI, or UI)
- Steps to reproduce, ideally with a minimal example
- Any suggested fix or mitigation

Please remove real credentials, tokens, and other secrets from anything you share.

## What to expect

The maintainer will acknowledge your report, investigate, and work on a fix. Please allow a reasonable opportunity to release a fix before disclosing the issue publicly. Reporters who act in good faith will be credited unless they prefer to remain anonymous.
