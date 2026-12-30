"""Role to permission mapping. The backend enforces this; the UI only mirrors it.

The same matrix in words, with the reasons, is in docs/ROLES.md. What a permission reaches is also
limited to the user's facilities: see app/services/scope.py.
"""

from enum import StrEnum


class Permission(StrEnum):
    DASHBOARD_VIEW = "dashboard.view"  # the dashboard of one's own role, and the station list
    # Conversations
    TRANSCRIPTS_VIEW = "transcripts.view"  # stored transcripts, their audio and what they led to
    LIVE_VIEW = "live.view"  # calls in progress
    MONITORING_MANAGE = "monitoring.manage"  # start calls, switch feeds, control one's own calls
    RECORDINGS_UPLOAD = "recordings.upload"
    INTELLIGENCE_VIEW = "intelligence.view"  # how the AI read past conversations
    # Alerts and incidents
    ALERTS_VIEW = "alerts.view"
    ALERTS_REVIEW = "alerts.review"  # take any step at all on an alert or incident
    ALERTS_RESPOND = "alerts.respond"  # the officer's steps: acknowledge, escalate, open incidents
    ALERTS_ASSIGN = "alerts.assign"  # the superintendent's: assign, decide escalations, approve closure
    # Analysis
    ANALYSIS_RUN = "analysis.run"  # patterns and comparisons
    FINDINGS_SUBMIT = "findings.submit"
    FINDINGS_RECEIVE = "findings.receive"
    # Reports
    REPORTS_VIEW = "reports.view"
    PERFORMANCE_VIEW = "performance.view"  # what each officer did
    # Administration
    TELEPHONES_MANAGE = "telephones.manage"
    AUDIT_VIEW = "audit.view"
    USERS_MANAGE = "users.manage"
    SETTINGS_MANAGE = "settings.manage"


P = Permission
ADMINISTRATOR = "administrator"

ROLE_DEFINITIONS: dict[str, dict] = {
    ADMINISTRATOR: {
        "label": "Administrator",
        "description": "Runs the system: accounts, facilities, settings, security. Reads no conversations.",
        "permissions": {
            P.DASHBOARD_VIEW, P.USERS_MANAGE, P.TELEPHONES_MANAGE, P.SETTINGS_MANAGE, P.AUDIT_VIEW,
            P.REPORTS_VIEW, P.PERFORMANCE_VIEW,
        },
    },
    "superintendent": {
        "label": "Superintendent",
        "description": "Oversees operations: assigns work, decides escalations, approves closures.",
        "permissions": {
            P.DASHBOARD_VIEW, P.TRANSCRIPTS_VIEW, P.LIVE_VIEW, P.INTELLIGENCE_VIEW, P.ALERTS_VIEW,
            P.ALERTS_REVIEW, P.ALERTS_ASSIGN, P.FINDINGS_RECEIVE, P.REPORTS_VIEW,
            P.PERFORMANCE_VIEW,
        },
    },
    "officer": {
        "label": "Monitoring Officer",
        "description": "Monitors calls, responds to alerts and investigates incidents.",
        "permissions": {
            P.DASHBOARD_VIEW, P.TRANSCRIPTS_VIEW, P.LIVE_VIEW, P.MONITORING_MANAGE,
            P.RECORDINGS_UPLOAD, P.ALERTS_VIEW, P.ALERTS_REVIEW, P.ALERTS_RESPOND,
            P.FINDINGS_RECEIVE,
        },
    },
    "analyst": {
        "label": "Analyst",
        "description": "Studies past conversations and reports findings. Cannot act on alerts.",
        "permissions": {
            P.DASHBOARD_VIEW, P.TRANSCRIPTS_VIEW, P.INTELLIGENCE_VIEW, P.ALERTS_VIEW,
            P.ANALYSIS_RUN, P.FINDINGS_SUBMIT, P.REPORTS_VIEW,
        },
    },
}


def permissions_for(role: str) -> set[Permission]:
    definition = ROLE_DEFINITIONS.get(role)
    return definition["permissions"] if definition else set()


def roles_with(permission: Permission) -> list[str]:
    return [name for name, role in ROLE_DEFINITIONS.items() if permission in role["permissions"]]
