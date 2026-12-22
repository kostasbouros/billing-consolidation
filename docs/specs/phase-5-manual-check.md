# Phase 5: owner's manual check

Spec `must_have[13]`. Run it once on your machine against the Docker stack, then fill in the result
at the bottom. It uses no real data. Delete the throwaway users afterwards if you like.

Before you start:
- `.env` has `TOTP_ENCRYPTION_KEY` (make one with the `python -c` line in the README).
- An authenticator app is on your phone.
- Run `docker compose up --build`.

| # | Do this | Expect |
|---|---|---|
| 1 | Open <http://localhost:5173> and sign in as `ADMIN_EMAIL`. | "Set up two-factor sign-in" (first time), or "Two-factor sign-in". |
| 2 | First time: "Show my setup key", add it to the app, enter the code. | 8 recovery codes. Keep them, then "I have saved these codes". |
| 3 | Sign out, sign in again, enter the current code. | The app opens. |
| 4 | Administration → Users → Add a user: an e-mail of yours, role Analyst. | The user is listed as Active with role Analyst. |
| 5 | "Manage …" → "Create a set-password link" → "Copy link". | The link is shown once. Closing and reopening the panel hides it. |
| 6 | Open the link in a private window and set a 12+ character password. | "Your password is set." The address bar no longer holds the token. |
| 7 | Open the same link again and set a password. | "This link is wrong, already used or expired." |
| 8 | Sign in as the Analyst in the private window. | The app opens with no code step and no Administration link. |
| 9 | Type `#/admin/users` after the address as the Analyst. | "No access". |
| 10 | As the Administrator: Administration → Audit log. | Rows for steps 1 to 8: `auth.login`, `auth.totp_enroll`, `auth.totp_confirm`, `auth.second_step`, `user.create`, `user.reset_link`, `user.password_reset`, the Analyst's `auth.login`. |
| 11 | Open the details of `user.create`. | Before: "Nothing (the record did not exist)"; After: e-mail, name and roles, with no password or hash. |
| 12 | Last, as it locks you out for a while: sign out, sign in as the Administrator, and enter a wrong code 5 times. | Each time "Wrong code, try again". A 6th try with the correct code gets the same answer, until the wrong codes are 15 minutes old. |

Result (owner fills in):
- Date:
- Steps that failed, and what happened:
- Confirmed by:
