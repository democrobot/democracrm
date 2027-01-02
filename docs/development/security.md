# Security

This page covers the security features built into the app, and how to run them.

## Logging in to the admin

### Admin address

The admin is served at `DJANGO_ADMIN_URL`, which defaults to `admin/`. On a server, set it to a path only staff know, such as `staff-7c2f/`. This doesn't replace the protections below, but it filters out most automated login attempts.

### Two-factor login

When `DJANGO_ADMIN_REQUIRE_2FA` is on, logging in to the admin takes two steps. Staff enter their email and password, then a six-digit code from an authenticator app or a one-time backup code. It's on by default in production and off in development. Staff without a verified device can't use the admin at all.

Setting up the first account on a new server:

```sh
python manage.py createsuperuser
# Prints a one-time backup code to log in with:
python manage.py addstatictoken you@example.org
```

Then, in the admin:

1. Go to **OTP_TOTP → TOTP devices → Add**, choose your account and name the device (for example "phone").
2. Open the device's **QR Code** link and scan it with an authenticator app (any TOTP app works).
3. Log out and back in with a code from the app.

Add more backup codes under **OTP_Static → Static devices**, and keep them somewhere safe. If someone loses their phone, a superuser can delete their TOTP device and give them a backup code.

### Failed logins and lockouts

After 5 failed logins for the same email from the same IP address, that combination is locked out for an hour. The lockout refuses even the right password, and the response is HTTP 429. A successful login resets the count. Because the lock is on the email and IP address together, someone on another network can't lock a real user out.

To lift a lockout early:

```sh
python manage.py axes_reset_username you@example.org
python manage.py axes_reset   # everyone
```

Failed attempts are listed in the admin under **Axes**. Behind a reverse proxy, set `DJANGO_TRUSTED_PROXY_COUNT` to the number of proxies (production defaults to 1), so the real client address is used rather than the proxy's.

### Passwords

Passwords must be at least 12 characters, and are checked against a list of common passwords. New passwords are hashed with Argon2. Older hashes keep working and are upgraded to Argon2 the next time each person logs in.

## Audit log

Changes to user accounts, organization accounts, groups and two-factor devices are recorded with who made them, when, and from which IP address. Password hashes are never recorded. Find the records in the admin under **Auditlog → Log entries**. Edits to other records made through the admin are in each record's **History**.

## Content Security Policy

Every page is sent a `Content-Security-Policy` header, set by `SECURE_CSP` in `appserver/settings/base.py`. Pages can load scripts and styles only from this site, from `cdn.jsdelivr.net`, or from inline blocks that carry the page's nonce:

```html
<script nonce="{{ csp_nonce }}">
  ...
</script>
```

An inline `<script>` or `style="..."` attribute without the nonce is blocked, and so is a script from any other host. To use a new outside service, add its host to the right directive in `SECURE_CSP`. Load CDN files at a pinned version, with an `integrity` hash.

Every page also sends a `Permissions-Policy` header that turns off browser features the site doesn't use, such as the camera and location. The list is in `appserver/middleware.py`.

## Limits on public features

A page that anyone can use and that costs money or a lot of work needs a limit per visitor. Call `over_limit` from `core/rate_limit.py`, as `address_lookup` in `core/views.py` does, and answer with HTTP 429 when it returns true.

## Analytics

PostHog analytics load only if `POSTHOG_API_KEY` is set. Without it, no visitor data goes to PostHog.

## Database roles

On a server, the app shouldn't connect as a database superuser. Use one role to own the schema and run migrations, and a second, less powerful role for the running app:

```sql
-- Owns the tables; used only to run migrations.
CREATE ROLE democracrm_owner LOGIN PASSWORD '...';
CREATE DATABASE democracrm OWNER democracrm_owner;
\c democracrm
CREATE EXTENSION IF NOT EXISTS postgis;
-- Lock down the public schema (PostgreSQL 15+ already does this).
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO democracrm_owner;

-- Used by the running app: read and write rows, no schema changes.
CREATE ROLE democracrm_app LOGIN PASSWORD '...';
GRANT CONNECT ON DATABASE democracrm TO democracrm_app;
GRANT USAGE ON SCHEMA public TO democracrm_app;
ALTER DEFAULT PRIVILEGES FOR ROLE democracrm_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO democracrm_app;
ALTER DEFAULT PRIVILEGES FOR ROLE democracrm_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO democracrm_app;
```

Run `migrate` with `DATABASE_URL` set to the owner role, and the app with the app role. Even if the app is compromised, it then can't drop tables or change the schema. Set `sslmode=require` in `DATABASE_URL` when the database is on another host. The local Docker database is development-only, which is why it uses one role with no password.
