# Security Policy

## Supported Versions

| Version | Supported |
| --- | --- |
| `main` / current release | ✅ Supported |
| Older releases | ❌ Not supported |

## Reporting a Vulnerability

Please report security issues privately - **do not open a public issue**.

1. **Preferred:** use GitHub's private vulnerability reporting:
   <https://github.com/bytecodediary/hello/security/advisories/new>.
2. **Alternative:** email **security@greywolfx.com**. If you do not get an
   acknowledgement within a week, try the GitHub advisory form again.

Include as much detail as you can:

- a description of the vulnerability and its impact;
- steps to reproduce (or a proof of concept);
- affected versions, endpoints or configuration;
- logs or screenshots, with secrets redacted.

Do not attach real credentials, customer data or live tokens.

## What to Expect

- We aim to acknowledge reports within **48 hours**.
- We confirm the issue, prepare a fix and coordinate disclosure with you.
- After a fix ships we publish a GitHub security advisory and credit the
  reporter unless they prefer to stay anonymous.
- Please give us a reasonable window before public disclosure.

## Scope

In scope:

- Authentication and authorization (login, sessions, JWT cookies, CSRF)
- Access control and privilege escalation
- API validation and data exposure (PII, financial data)
- Injection (SQL, command, template), XSS, SSRF
- Payment handling and the M-Pesa callback path
- Secrets or credentials committed to the repository

Out of scope:

- Social engineering and phishing
- Denial-of-service / volumetric attacks
- Issues in unsupported or outdated deployments
- Findings that require a compromised developer machine

## Security Practices

- Keep deployments current and audit your own infrastructure.
- Use strong unique passwords and require 2FA for administrative accounts
  before production launch.
- Never commit `.env` files, keys or customer data; see `.gitignore`.
- Report responsibly - good-faith research under this policy will not be
  pursued legally.

## Thank You

We appreciate the security researchers who help keep Nyumba and its users
safe. Reporters are credited in the advisory unless they ask not to be.
