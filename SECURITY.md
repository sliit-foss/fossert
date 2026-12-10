# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a security problem.

Report it privately through GitHub: open the **Security** tab of this repository and choose **Report a vulnerability**. Include the steps to reproduce it and what an attacker could do with it.

The maintainers will reply as soon as they can and will tell you when a fix is released.

## Scope

FOSSert handles participant names and email addresses, Gmail SMTP credentials and an admin account. Reports about any of the following are especially useful:

- Reading or changing participant data, certificates or delivery state without an admin session
- Bypassing admin login, session handling or the login rate limit
- Sending email, or sending it twice, without an explicit admin action
- Forging, altering or un-revoking a certificate record

## Deployment checklist

- Set `SUPERUSER_PASSWORD` to a long random value. There is no default account.
- Set `FRONTEND_ORIGIN` to the `https://` address the admin UI is served from, so the session cookie is marked `Secure`.
- Serve the frontend and `/api` from the same origin.
- Behind a reverse proxy, set `FORWARDED_ALLOW_IPS` to the proxy's address so the login limit sees real client addresses. Without it every visitor shares one allowance; with `*` the address can be spoofed.
- Give the MongoDB user a long random password and do not expose MongoDB on a public port without authentication.
- Keep `.env` out of version control, and share secrets through a password manager.
