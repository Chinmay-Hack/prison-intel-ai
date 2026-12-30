# Roles

Four roles with different work. The rules are in one place, `backend/app/core/permissions.py`, and the
server checks them on every request. The menu and the buttons only follow them. User Accounts shows the
same matrix, read from the server.

| | Administrator | Superintendent | Monitoring Officer | Analyst |
|---|---|---|---|---|
| **Purpose** | Runs the system | Oversees operations and decides | Monitors calls and responds | Studies past conversations |
| **First screen** | System Overview: health, accounts, facilities, telephones, security events | Operations Overview: each facility, escalations, closures to approve, workload, trends | My Work: calls in progress with live transcript, incoming and assigned alerts, own incidents and activity | Analysis Overview: transcript search, trends, categories, recurring patterns |

## Who may do what

| Permission | Administrator | Superintendent | Officer | Analyst |
|---|:-:|:-:|:-:|:-:|
| Own dashboard, telephone list | yes | yes | yes | yes |
| Follow calls in progress | | yes | yes | |
| Start calls, switch feeds | | | yes | |
| Upload recorded audio | | | yes | |
| Read transcripts, listen to audio | | yes | yes | yes |
| How the AI read past conversations | | yes | | yes |
| See alerts and incidents | | yes | yes | read only |
| Acknowledge, escalate, open incidents | | | yes | |
| Assign work, decide escalations, approve closures | | yes | | |
| Patterns and incident comparison | | | | yes |
| Send findings | | | | yes |
| Receive and answer findings | | yes | yes | |
| Reports and their CSV files | yes, without titles | yes | | yes |
| Each officer's work in reports | yes | yes | | |
| Facilities and telephones | yes | | | |
| Give a telephone a new access number | yes | | | |
| See access numbers of telephones | yes | | yes | |
| See the QR codes of a call | | in calls they control | in calls they control | |
| Accounts, roles, passwords of others | yes | | | |
| AI, sign-in and retention settings | yes | | | |
| System Health: AI model, GPU, memory, errors, *Test again* | yes | | | |
| Whether the AI works | yes | yes | yes | yes |
| Audit trail | yes | | | |

## Rules on top of the matrix

- **Facilities.** An account covers all facilities or a chosen list. Everything outside the list does
  not exist for that person: lists leave it out, and a direct request gets "not found" and an entry in
  the audit trail. Conversations without a recorded facility are shown only to accounts for all facilities.
- **Incidents.** An officer sees the incidents they opened, are responsible for or hold an alert of.
- **Closing an incident takes two people.** The officer asks with a result. The superintendent approves,
  or asks for further investigation with a reason.
- **Nobody changes their own role, facilities or account status**, not even an administrator. The last
  active administrator cannot be removed.
- **A changed role, facility list or password ends every session of that account.**
- **A password set by an administrator works only until the first sign-in.** Then the person must choose
  their own before anything else answers.
- **Accounts are switched off, never deleted**, so the history keeps its names.
- **Categories cannot be switched off.** An administrator can only raise the lowest priority of one, so
  no setting can silence a kind of alert.
- **Refused requests are in the audit trail** under Audit and Security, *Refused access*.

## Before this change

All four roles opened the same dashboard. The administrator had everything a superintendent had plus
Settings, read every conversation and could resolve alerts. Officers and superintendents had nearly the
same menu and the same steps, and either could close an incident alone. The analyst had that dashboard
with the text removed. No account was limited to a facility, and accounts could not be managed in the app.

Accounts that existed before keep access to all facilities until an administrator limits them.
An alert that an administrator held before stays with them until a superintendent assigns it to an officer.

## How it is tested

`backend/tests/test_roles.py` asks every protected address as each role, and tries facilities, self-promotion
and foreign records. `frontend/src/tests/roles.test.tsx` checks menus, dashboards and closed screens.
