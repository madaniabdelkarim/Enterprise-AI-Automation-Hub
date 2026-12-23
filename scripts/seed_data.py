"""Seed the demo environment for the fictional company 'Nexora Industries'.

All data is SYNTHETIC. Running this script twice is safe (it skips when demo
users already exist). Use --reset to start from an empty database.

Usage:  python scripts/seed_data.py [--reset]
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import get_settings  # noqa: E402
from backend.database import connect, init_db  # noqa: E402
from backend.models import Role  # noqa: E402
from backend.repositories.tickets import TicketRepository  # noqa: E402
from backend.repositories.users import UserRepository  # noqa: E402
from backend.repositories.workflows import WorkflowRepository  # noqa: E402
from backend.security import utcnow  # noqa: E402
from backend.workflows.engine import WorkflowEngine  # noqa: E402

rng = random.Random(42)

COMPANY = "Nexora Industries (fictional demo company)"

DEMO_USERS = [
    ("admin", "Amina Rahman — IT Manager", Role.admin, "service_desk", "Admin#Demo2026"),
    ("karim.tech", "Karim Benali — Infrastructure Technician", Role.technician, "infrastructure", "Tech#Demo2026"),
    ("lea.tech", "Lea Moreau — Security Technician", Role.technician, "security", "Tech#Demo2026"),
    ("sophie.martin", "Sophie Martin — Finance Analyst (requester)", Role.requester, "service_desk", "User#Demo2026"),
]

REQUESTERS = [f"EMP-{i:04d}" for i in range(1, 13)] + ["sophie.martin"]

TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "password_reset": [
        ("Password reset request", "My password expired this morning and I cannot sign in to my workstation. I need a password reset to continue working."),
        ("Forgot my password", "I forgot my password after the holidays. Please help me reset it, I have verified my identity with my manager."),
    ],
    "vpn": [
        ("VPN connection problem", "The VPN client fails to connect since yesterday. Error 442: tunnel timeout. I am working remotely and cannot reach internal tools."),
        ("VPN keeps disconnecting", "My VPN session drops every 10 minutes. MFA prompt appears again each time. Internet otherwise works fine."),
    ],
    "account_access": [
        ("Cannot access my account", "My account appears locked after several failed sign-in attempts. Access denied message on the finance portal."),
        ("Access request: shared drive", "I need read access to the finance shared drive for the quarterly audit. My manager has approved this request."),
        ("Account locked out", "Locked out of my account this morning, I cannot work. Please unlock before the 10am meeting."),
    ],
    "software_install": [
        ("Software installation request", "Please install Power BI Desktop on my laptop for the new reporting project. It is in the approved catalogue."),
        ("License request for Visio", "I need a Visio licence to document network diagrams for the infrastructure team."),
    ],
    "suspicious_email": [
        ("Suspicious email report", "I received a suspicious email claiming to be from IT asking for my password via a link. I did not click. Please investigate."),
        ("Phishing attempt reported", "Phishing email with an attachment invoice_urgent.zip received by several colleagues. Reporting as a potential security incident."),
    ],
    "network": [
        ("Network connectivity issue", "No internet on the 3rd floor since 9am. Several colleagues affected. Wi-Fi associates but no traffic passes."),
        ("Slow network connection", "Very slow connection and high latency on the wired network in building B since the weekend."),
    ],
    "hardware": [
        ("Hardware malfunction: laptop", "My laptop screen flickers and the battery no longer charges. Device is 3 years old, still under warranty."),
        ("Faulty keyboard", "Several keys on my keyboard stopped working after a coffee spill. Requesting replacement."),
    ],
    "other": [
        ("New starter setup", "New team member starting Monday, needs standard equipment and accounts prepared."),
        ("Meeting room display issue", "The meeting room display does not detect HDMI input anymore."),
    ],
}

RESOLUTION_NOTES = {
    "password_reset": "Identity verified; password reset performed via standard tooling; user confirmed sign-in.",
    "vpn": "MFA token re-registered and VPN client updated; tunnel stable after gateway failover test.",
    "account_access": "Entitlements verified against access matrix; group membership corrected; access confirmed.",
    "software_install": "Approved software deployed via endpoint management; licence assigned; user confirmed.",
    "suspicious_email": "Message preserved as evidence; sender blocked; mail-flow search found no other recipients; credentials reset as precaution.",
    "network": "Faulty switch uplink replaced; connectivity restored and verified across the floor.",
    "hardware": "Warranty replacement arranged; loaner device issued; data migrated by endpoint support.",
    "other": "Request handled by service desk; requester confirmed completion.",
}

TEAM = {
    "password_reset": "service_desk", "vpn": "infrastructure", "account_access": "access_management",
    "software_install": "endpoint_support", "suspicious_email": "security", "network": "infrastructure",
    "hardware": "endpoint_support", "other": "service_desk",
}


def seed(reset: bool = False) -> None:
    settings = get_settings()
    path = settings.resolved_database_path()
    if reset and path.exists():
        path.unlink()
        print(f"Removed existing database: {path}")
    conn = connect(path)
    init_db(conn)

    users = UserRepository(conn)
    if users.count() > 0:
        print("Database already seeded — nothing to do. Use --reset to reseed.")
        return

    print(f"Seeding demo data for {COMPANY}")
    for username, display, role, team, password in DEMO_USERS:
        users.create(username, display, role, team, password)
    print(f"  {len(DEMO_USERS)} demo users created")

    tickets = TicketRepository(conn)
    now = utcnow()
    created_ids: dict[str, list[str]] = {cat: [] for cat in TEMPLATES}
    n_tickets = 84
    for _i in range(n_tickets):
        category = rng.choice(list(TEMPLATES.keys()))
        title, description = rng.choice(TEMPLATES[category])
        created_at = now - timedelta(days=rng.randint(0, 89), hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
        requester = rng.choice(REQUESTERS)
        ticket = tickets.create(title, description, requester, category=category,
                                priority="medium", source="seed", created_at=created_at)
        created_ids[category].append(ticket.id)
        # Lifecycle: most historical tickets are resolved/closed.
        age_days = (now - created_at).days
        roll = rng.random()
        if age_days > 3 and roll < 0.72:
            hours = rng.randint(2, 72)
            tickets.update_fields(ticket.id, "seed", {"assigned_team": TEAM[category],
                                                      "resolution_notes": RESOLUTION_NOTES[category]})
            tickets.set_status(ticket.id, "triaged", "seed", "Triaged")
            tickets.set_status(ticket.id, "in_progress", "seed", "Work started")
            tickets.set_status(ticket.id, "resolved", "seed", "Resolved")
            if roll < 0.45:
                tickets.set_status(ticket.id, "closed", "seed", "Closed after requester confirmation")
            resolved_at = created_at + timedelta(hours=hours)
            conn.execute("UPDATE tickets SET resolved_at = ?, updated_at = ? WHERE id = ?",
                         (resolved_at.isoformat(), resolved_at.isoformat(), ticket.id))
            conn.commit()
        elif roll < 0.85:
            tickets.update_fields(ticket.id, "seed", {"assigned_team": TEAM[category]})
            tickets.set_status(ticket.id, "triaged", "seed", "Triaged")
            tickets.set_status(ticket.id, "in_progress", "seed", "Work started")
        else:
            tickets.set_status(ticket.id, "triaged", "seed", "Triaged")
    print(f"  {n_tickets} synthetic tickets created across 90 days")

    # Run REAL workflows through the engine so execution history is genuine.
    engine = WorkflowEngine(conn, settings, sleep=lambda s: None)
    wf_repo = WorkflowRepository(conn)

    def pick(cat: str, k: int) -> list[str]:
        return rng.sample(created_ids[cat], min(k, len(created_ids[cat])))

    for tid in pick("vpn", 4) + pick("password_reset", 3) + pick("network", 3) + pick("software_install", 2):
        engine.start("standard_support", tid, "admin")
    for tid in pick("suspicious_email", 4):
        engine.start("security_incident", tid, "admin")
    access_ids = pick("account_access", 5)
    for tid in access_ids:
        engine.start("access_request", tid, "admin")

    # Decide some access approvals to demonstrate both outcomes; leave others pending.
    pending = wf_repo.list_approvals(status="pending")
    access_pending = [a for a in pending if a["step_name"] == "manager_approval"]
    for i, approval in enumerate(access_pending):
        if i >= 3:
            break  # leave the rest pending for the Approvals Center demo
        decision = "approved" if i % 2 == 0 else "rejected"
        wf_repo.decide_approval(approval["id"], decision, "admin",
                                "Approved — entitlements verified." if decision == "approved"
                                else "Rejected — access not justified for current role.")
        engine.run(approval["execution_id"])

    # One security approval decided, the rest pending for the demo.
    sec_pending = [a for a in wf_repo.list_approvals(status="pending") if a["step_name"] == "security_lead_approval"]
    if sec_pending:
        wf_repo.decide_approval(sec_pending[0]["id"], "approved", "admin", "Containment verified by security lead.")
        engine.run(sec_pending[0]["execution_id"])

    executions = wf_repo.list_executions(limit=500)
    print(f"  {len(executions)} real workflow executions "
          f"({sum(1 for e in executions if e['status'] == 'completed')} completed, "
          f"{sum(1 for e in executions if e['status'] == 'awaiting_approval')} awaiting approval)")
    print("Seed complete. Demo logins are documented in README.md (synthetic accounts).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset", action="store_true", help="delete the existing database first")
    args = parser.parse_args()
    seed(reset=args.reset)
