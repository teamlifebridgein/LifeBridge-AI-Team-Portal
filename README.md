# LifeBridge AI — Private Team Portal

A private, invite-only internal workspace for selected LifeBridge AI team members. There is no public registration route. The administrator creates accounts and shares the credentials privately.

## Included
- Admin dashboard with member, active-account, task and open-task counts
- Admin-created member accounts; roles: Team Head, Developer, Researcher, Designer and Member
- Enable/disable member access and update member roles
- Task assignment, due dates and task status workflow
- Members can submit work by moving a task to **Under Review**; Admin can approve it as **Completed**
- Team announcements and meeting schedule with optional meeting links
- Member idea box and admin idea review
- Personal profile and password update
- Admin activity log
- Responsive dark/navy and teal interface

## Run on Windows
1. Install Python 3.11 or newer.
2. Open CMD in this project folder.
3. Run:
   ```bat
   py -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   copy .env.example .env
   ```
4. Open `.env` and set a strong, unique `ADMIN_PASSWORD` and a long random `SESSION_SECRET`. Do not share the admin account. Keep `.env` private.
5. Start the server:
   ```bat
   uvicorn app.main:app --reload
   ```
6. Open `http://127.0.0.1:8000`.

Default admin username is `founder`; the password is whatever you set as `ADMIN_PASSWORD` in `.env`. On first launch, the admin account is created in `portal.db`. If you change `ADMIN_PASSWORD` after the database has already been created, the existing account password does not automatically change; use the Profile page or reset the local database only if it contains no data you need.

## Deploying publicly but keeping it private
- Deploy behind HTTPS and set `COOKIE_SECURE=true`.
- Use a managed persistent database and persistent storage; do not rely on an ephemeral server filesystem for `portal.db`.
- Set strong environment secrets in the hosting dashboard; never upload `.env` or `portal.db` to GitHub.
- Add rate limiting, MFA, password reset, backups and monitoring before real-world production use.
- Restrict admin access and share member credentials privately. This starter uses username/password login; email invitations and OTP are not implemented.
- Do not store patient or emergency medical information in this team portal. LifeBridge AI emergency operations should remain separate.

This is a functional starter/prototype, not a security-certified enterprise system.
