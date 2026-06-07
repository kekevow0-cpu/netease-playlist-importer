# Security Policy

This app reads the local NetEase Cloud Music client Cookie store to perform actions on the user's own account.

## Supported use

- Run only on your own computer.
- Use only with your own NetEase Cloud Music account.
- Keep the server bound to `127.0.0.1`.

## Reporting a vulnerability

Please open a private security advisory on GitHub if available, or contact the maintainers privately.

Examples of security-sensitive issues:

- Cookie values being printed or saved in logs.
- The local server listening on public interfaces.
- Uploaded spreadsheets being sent to third-party services.
- Cross-site request behavior that could trigger imports without user intent.

## Non-goals

This project does not bypass NetEase account security, copyright restrictions, regional restrictions, membership limits, or removed-track restrictions.
