# API endpoints

Written by `python -m app.write_api_docs`. While the backend runs in development, the full request and response shapes are at http://localhost:8000/api/docs.

Every endpoint except sign-in needs a signed-in officer. The last column names the permission the server checks on each request. **see note**: any signed-in officer, or the endpoint checks access itself (sign-in, sign-out and the live WebSocket, which checks the sign-in and both monitoring permissions again before every message).

| Method | Path | What it does | Permission |
|---|---|---|---|
| `GET` | `/api/alerts` | List alerts | alerts.view |
| `GET` | `/api/alerts/export.csv` | Conversation text is left out on purpose: exported files leave the access controls. | alerts.view, reports.view |
| `GET` | `/api/alerts/notifications` | For the pop-ups and the counter. Only people who act on alerts, only alerts they may see. | alerts.review |
| `POST` | `/api/alerts/read` | The person asking has seen these alerts. Nothing about the alerts changes, for anybody. | alerts.review |
| `GET` | `/api/alerts/{code}` | Get alert | alerts.view |
| `POST` | `/api/alerts/{code}/acknowledge` | Acknowledge | alerts.review |
| `POST` | `/api/alerts/{code}/assign` | Assign | alerts.review |
| `GET` | `/api/alerts/{code}/earlier-calls` | The same expressions in earlier calls of this telephone. It links calls, never people. | alerts.view, transcripts.view |
| `POST` | `/api/alerts/{code}/escalate` | Escalate | alerts.review |
| `POST` | `/api/alerts/{code}/finding` | The officer's own conclusion after reviewing the evidence. | alerts.review |
| `POST` | `/api/alerts/{code}/remarks` | Add remark | alerts.review |
| `POST` | `/api/alerts/{code}/reopen` | Reopen | alerts.review |
| `POST` | `/api/alerts/{code}/resolve` | Resolve | alerts.review |
| `GET` | `/api/analysis/incidents` | Two to four incidents side by side, and what they have in common. | analysis.run, transcripts.view |
| `GET` | `/api/analysis/patterns` | Patterns | analysis.run, transcripts.view |
| `GET` | `/api/audit` | Read audit trail | audit.view |
| `POST` | `/api/auth/login` | Login | see note |
| `POST` | `/api/auth/logout` | Logout | see note |
| `GET` | `/api/auth/me` | Me | see note |
| `GET` | `/api/dashboard/activity` | Latest officer actions on alerts, incidents and live sessions. Officers see their own. | alerts.review |
| `GET` | `/api/dashboard/admin` | Accounts, setup and security events. Nothing about conversations. | audit.view, users.manage |
| `GET` | `/api/dashboard/analyst` | What there is to search, and the analyst's own findings. | analysis.run |
| `GET` | `/api/dashboard/officer` | The officer's own work. | alerts.respond |
| `GET` | `/api/dashboard/overview` | Overview | alerts.view |
| `GET` | `/api/dashboard/superintendent` | What is open in each facility and what waits for a decision. | alerts.assign |
| `GET` | `/api/facilities` | List facilities | dashboard.view |
| `POST` | `/api/facilities` | Create | telephones.manage |
| `PATCH` | `/api/facilities/{code}` | Change | telephones.manage |
| `GET` | `/api/findings` | List findings | see note |
| `POST` | `/api/findings` | Submit | findings.submit |
| `GET` | `/api/findings/recipients` | Recipients | findings.submit |
| `GET` | `/api/findings/{code}` | Read | see note |
| `POST` | `/api/findings/{code}/answer` | Answer | findings.receive |
| `GET` | `/api/health` | Public, and deliberately says nothing about the internals. | see note |
| `GET` | `/api/incidents` | List incidents | alerts.view, transcripts.view |
| `POST` | `/api/incidents` | Create incident | alerts.respond |
| `GET` | `/api/incidents/{code}` | Get incident | alerts.view, transcripts.view |
| `POST` | `/api/incidents/{code}/alerts` | Link alerts | alerts.review |
| `POST` | `/api/incidents/{code}/alerts/{alert_code}/unlink` | Unlink alert | alerts.review |
| `POST` | `/api/incidents/{code}/closure` | An officer reports the result and asks the superintendent to close the incident. | alerts.review |
| `POST` | `/api/incidents/{code}/officers` | Set officers | alerts.review |
| `POST` | `/api/incidents/{code}/remarks` | Add remark | alerts.review |
| `POST` | `/api/incidents/{code}/reopen` | Reopen | alerts.review |
| `POST` | `/api/incidents/{code}/resolve` | The superintendent approves the closure. | alerts.review |
| `POST` | `/api/incidents/{code}/return` | The superintendent asks for further investigation. | alerts.review |
| `POST` | `/api/incidents/{code}/start` | Start | alerts.review |
| `GET` | `/api/intelligence` | Conversations | intelligence.view, transcripts.view |
| `GET` | `/api/intelligence/engine` | Whether the AI has really answered. Administrators also see the model and its memory. | see note |
| `POST` | `/api/intelligence/engine/check` | Load the model and wait for one word from it. No conversation is sent. | settings.manage |
| `GET` | `/api/intelligence/evaluation` | The newest saved measurement on the held-out conversations, if there is one. | see note |
| `GET` | `/api/live` | Sessions | live.view, transcripts.view |
| `POST` | `/api/live` | Play one prerecorded conversation as if it were a call happening now. | live.view, monitoring.manage, transcripts.view |
| `POST` | `/api/live/calls` | Open a call on a station and wait for the two phones. | live.view, monitoring.manage, transcripts.view |
| `GET` | `/api/live/load` | Queues and delays of the models that serve all calls. | live.view, transcripts.view |
| `GET` | `/api/live/sources` | Sources | live.view, monitoring.manage, transcripts.view |
| `GET` | `/api/live/{code}` | Read | live.view, transcripts.view |
| `GET` | `/api/live/{code}/joining` | How the two phones join. Only for whoever may control this call. | live.view, transcripts.view |
| `POST` | `/api/live/{code}/joining/{side}` | Let another phone join on one side. The phone that was there loses its place. | live.view, transcripts.view |
| `POST` | `/api/live/{code}/pause` | Pause | live.view, transcripts.view |
| `POST` | `/api/live/{code}/resume` | Resume | live.view, transcripts.view |
| `GET` | `/api/live/{code}/sound` | The sound of a call in progress. Afterwards the stored recording has it. | live.view, transcripts.view |
| `POST` | `/api/live/{code}/stop` | Stop | live.view, transcripts.view |
| `GET` | `/api/officers` | Monitoring officers who work in the facilities of the person asking. | alerts.assign |
| `GET` | `/api/profile` | The signed-in officer's own details. | see note |
| `PATCH` | `/api/profile` | Change your own name and contact details. | see note |
| `POST` | `/api/profile/password` | Change your own password. Ends every session of the account, this one included. | see note |
| `DELETE` | `/api/profile/photo` | Remove your profile photo. | see note |
| `GET` | `/api/profile/photo` | Your own profile photo. | see note |
| `POST` | `/api/profile/photo` | Set your profile photo. The page sends a small square JPEG. | see note |
| `GET` | `/api/recordings` | List recordings | transcripts.view |
| `POST` | `/api/recordings` | Multipart form: file, title, authorization_reference, is_demo, location, language. | recordings.upload |
| `GET` | `/api/recordings/upload-rules` | Upload rules | recordings.upload |
| `GET` | `/api/recordings/{code}` | Get recording | transcripts.view |
| `GET` | `/api/recordings/{code}/audio` | Play audio | transcripts.view |
| `POST` | `/api/recordings/{code}/process` | Retry a failed recording, or analyze a finished transcript again. | recordings.upload |
| `GET` | `/api/reports` | Read report | reports.view |
| `GET` | `/api/reports/{section}.csv` | Titles are left out on purpose: exported files leave the access controls. | reports.view |
| `GET` | `/api/settings` | Read settings | settings.manage |
| `POST` | `/api/settings/categories` | The lowest priority of each category, for alerts raised from now on. | settings.manage |
| `POST` | `/api/settings/retention` | Saves the rule. The next hourly check, or /retention/run, applies it. | settings.manage |
| `GET` | `/api/settings/retention/preview` | How many conversations this rule would delete right now. | settings.manage |
| `POST` | `/api/settings/retention/run` | Run retention | settings.manage |
| `POST` | `/api/settings/security` | Sign-in limits. Session length counts from the next sign-in, the rest at once. | settings.manage |
| `GET` | `/api/system/health` | Which parts work. The technical details are filled in for administrators only. | see note |
| `GET` | `/api/system/load` | Use of the graphics card and memory of this computer. | settings.manage |
| `GET` | `/api/telephones` | List telephones | dashboard.view |
| `POST` | `/api/telephones` | Register | telephones.manage |
| `POST` | `/api/telephones/bulk` | Registers every telephone in the list, or none when one of them is refused. | telephones.manage |
| `GET` | `/api/telephones/next-code` | The number the next telephone gets when none is typed in. | telephones.manage |
| `GET` | `/api/telephones/{code}` | The station with its latest 50 calls. | transcripts.view |
| `PATCH` | `/api/telephones/{code}` | Change | telephones.manage |
| `POST` | `/api/telephones/{code}/access-number` | Give the telephone a new access number. Calls are joined with QR codes, not with it. | telephones.manage |
| `POST` | `/api/telephones/{code}/activate` | Activate | telephones.manage |
| `POST` | `/api/telephones/{code}/deactivate` | Deactivate | telephones.manage |
| `POST` | `/api/telephones/{code}/feed` | Connect or disconnect the simulated audio feed. No real line is involved. | monitoring.manage |
| `GET` | `/api/users` | List accounts | users.manage |
| `POST` | `/api/users` | Create account | users.manage |
| `GET` | `/api/users/roles` | What each role may do, straight from the rules the server enforces. | users.manage |
| `PATCH` | `/api/users/{user_id}` | Name, role and facilities. A new role or facility ends the person's sessions. | users.manage |
| `POST` | `/api/users/{user_id}/activate` | Activate | users.manage |
| `POST` | `/api/users/{user_id}/deactivate` | Deactivate | users.manage |
| `POST` | `/api/users/{user_id}/password` | The person has to choose their own password at the next sign-in. | users.manage |
