# Security Policy

## Reporting a vulnerability

Please report security issues privately rather than opening a public issue.
Use GitHub's **"Report a vulnerability"** (Security → Advisories) on this
repository, or contact the maintainer directly. We aim to acknowledge reports
within a few business days.

Please include:

- A description of the issue and its impact.
- Steps to reproduce (proof of concept if possible).
- Affected version / commit.

## Handling secrets

- Never commit credentials, private keys, tokens, or `*.env` files. These are
  ignored via `.gitignore`; if a secret is committed anyway, rotate it
  immediately — removing it from the working tree does **not** remove it from
  Git history.
- GitHub Personal Access Tokens stored by the Workbench are encrypted at rest
  (see `server/core/secrets.py`) using a key derived from `AW_SECRET`.
- `AW_SECRET` must be set to a strong, unique value in any non-development
  deployment. The application refuses to start in production with the built-in
  default.

## Supported environment

- Python 3.12–3.14.
- Dependencies are pinned in `server/requirements.txt` and
  `docs/requirements.txt` and are audited with `pip-audit` in CI.
