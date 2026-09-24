# CR-002 — Requester Self-Registration

## Status

Approved for the controlled v0.9 pre-release increment.

## Reason

The final SRS assumes registered users but does not define a practical account-creation path for
a new Requester. Requiring an Administrator to provision every reporting account would create an
avoidable usability barrier in the first-release workflow.

## Decision

Allow anonymous users to create a CampusCare account only with the `requester` software role.
Facility Coordinator, Maintenance Technician, and Administrator / Facility Manager accounts
remain Administrator-managed.

## Security controls

- The registration form does not expose a software-role field.
- The server forces `software_role=requester`; forged privileged-role input is ignored.
- Django's `UserCreationForm` performs password confirmation and configured password validation.
- Passwords are stored only through Django password hashing.
- Username and email uniqueness are validated without exposing privileged account details during
  sign-in.
- Workspace cards on the sign-in screen are visual context only; the authenticated `User.role`
  remains authoritative.

## Impact

- Requester registration route and authentication UI.
- Administrator user-management screens for privileged account creation.
- Registration, authentication, CSRF, password-hashing, and role-escalation tests.
- Help and README guidance.

The submitted Proposal and SRS PDFs were not modified.
