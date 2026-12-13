"""
Create incidents on behalf of employees stored in the Employee Master table.

For every employee (or a chosen few) the script creates incident(s) with:
  - Employee   = that Employee Master record (so Email, Username, 521 ID show on the form)
  - Caller     = the matching ServiceNow user (matched by email), else a fallback user
  - Platform   = claude / perplexity / notebooklm
  - Short description and Description = sample text

Setup:
    pip install requests python-dotenv

Create a file named .env in the same folder as this script:
    SNOW_INSTANCE_URL=https://dev511457.service-now.com
    SNOW_USERNAME=admin
    SNOW_PASSWORD=your_password
    SNOW_CALLER=admin            # optional: fallback caller user_name (defaults to SNOW_USERNAME)

Usage:
    python create_incidents_for_employees.py                      # 1 incident for every employee
    python create_incidents_for_employees.py --per-employee 2     # 2 incidents each
    python create_incidents_for_employees.py --ids aisdas1 anarao1  # only these 521 IDs
    python create_incidents_for_employees.py --dry-run            # show what would be created
    python create_incidents_for_employees.py --priority 1         # all incidents as P1
    (without --priority, incidents cycle through P1, P2, P3, P4)
"""

import argparse
import os
import random
import sys

import requests
from dotenv import load_dotenv

load_dotenv()  # reads the .env file in the current folder

INSTANCE = os.getenv("SNOW_INSTANCE_URL", "").rstrip("/")
USER = os.getenv("SNOW_USERNAME", "")
PASSWORD = os.getenv("SNOW_PASSWORD", "")
FALLBACK_CALLER = os.getenv("SNOW_CALLER") or USER

if not (INSTANCE and USER and PASSWORD):
    sys.exit("Missing SNOW_INSTANCE_URL, SNOW_USERNAME or SNOW_PASSWORD. Check your .env file.")

# Column names. Change if yours differ (check System Definition > Tables).
EMPLOYEE_TABLE = "u_employee_master"
EMPLOYEE_ID_COL = "u_521id"
EMPLOYEE_NAME_COL = "u_username"
EMPLOYEE_EMAIL_COL = "u_email"
INCIDENT_EMPLOYEE_FIELD = "u_employee"   # Reference field on the incident
INCIDENT_PLATFORM_FIELD = "u_platform"   # Choice field on the incident

# Priority is calculated by ServiceNow from Impact and Urgency (1 = High, 2 = Medium, 3 = Low).
# Wanted priority -> (impact, urgency). The default matrix is assumed; the script prints the
# priority ServiceNow actually calculated so you can verify it on your instance.
PRIORITY_MAP = {
    1: (1, 1),   # Critical
    2: (1, 2),   # High
    3: (2, 2),   # Moderate
    4: (3, 3),   # Low
}

HEADERS = {"Content-Type": "application/json", "Accept": "application/json"}
AUTH = (USER, PASSWORD)

SAMPLES = {
    "claude": [
        ("How to install Claude Desktop",
         "I need help installing Claude Desktop on my laptop. Please share the steps or the approved installer."),
        ("Getting training page when going to go/claude",
         "When I open go/claude I am redirected to a training page instead of Claude. Please check my access."),
    ],
    "perplexity": [
        ("Perplexity search returns no results", "Every query returns an empty answer since this morning."),
        ("Perplexity Pro access missing", "My account shows the free plan although a licence was assigned."),
        ("Perplexity citations not loading", "Source links are not clickable in answers."),
    ],
    "notebooklm": [
        ("Unauthorized error when opening NotebookLM link",
         "I get an 'Unauthorized' message when I click the NotebookLM link I was given. Please check my access."),
    ],
}


def api_get(table, params):
    r = requests.get(f"{INSTANCE}/api/now/table/{table}", auth=AUTH,
                     headers=HEADERS, params=params, timeout=30)
    r.raise_for_status()
    return r.json()["result"]


def get_employees(ids=None):
    query = f"{EMPLOYEE_ID_COL}IN{','.join(ids)}" if ids else ""
    return api_get(EMPLOYEE_TABLE, {
        "sysparm_query": query,
        "sysparm_fields": f"sys_id,{EMPLOYEE_ID_COL},{EMPLOYEE_NAME_COL},{EMPLOYEE_EMAIL_COL}",
        "sysparm_limit": 500,
    })


def find_user_by_email(email, cache):
    """Find the sys_user with this email. Returns sys_id or None."""
    if not email:
        return None
    if email not in cache:
        res = api_get("sys_user", {"sysparm_query": f"email={email}",
                                   "sysparm_fields": "sys_id", "sysparm_limit": 1})
        cache[email] = res[0]["sys_id"] if res else None
    return cache[email]


def create_incident(payload):
    r = requests.post(f"{INSTANCE}/api/now/table/incident", auth=AUTH,
                      headers=HEADERS, json=payload, timeout=30)
    if r.status_code != 201:
        raise RuntimeError(f"Create failed ({r.status_code}): {r.text}")
    return r.json()["result"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-employee", type=int, default=1, help="incidents per employee")
    ap.add_argument("--ids", nargs="*", help="only these 521 IDs, e.g. aisdas1 anarao1")
    ap.add_argument("--priority", type=int, choices=sorted(PRIORITY_MAP),
                    help="force one priority (1-4). Default: cycle through 1, 2, 3, 4")
    ap.add_argument("--dry-run", action="store_true", help="print only, do not create")
    args = ap.parse_args()

    employees = get_employees(args.ids)
    if not employees:
        sys.exit("No employees found. Check the table and column names at the top of the script.")

    fallback = api_get("sys_user", {"sysparm_query": f"user_name={FALLBACK_CALLER}",
                                    "sysparm_fields": "sys_id", "sysparm_limit": 1})
    if not fallback:
        sys.exit(f"Fallback caller '{FALLBACK_CALLER}' not found. Set SNOW_CALLER in .env.")
    fallback_id = fallback[0]["sys_id"]

    cache = {}
    created = 0
    priorities = sorted(PRIORITY_MAP)
    counter = 0
    for emp in employees:
        caller_id = find_user_by_email(emp.get(EMPLOYEE_EMAIL_COL), cache) or fallback_id
        for _ in range(args.per_employee):
            platform = random.choice(list(SAMPLES))
            short_desc, desc = random.choice(SAMPLES[platform])

            # Pick the wanted priority: forced with --priority, otherwise cycle 1,2,3,4,1,2...
            wanted = args.priority or priorities[counter % len(priorities)]
            counter += 1
            impact, urgency = PRIORITY_MAP[wanted]

            payload = {
                "caller_id": caller_id,
                "short_description": short_desc,
                "description": desc,
                INCIDENT_PLATFORM_FIELD: platform,
                INCIDENT_EMPLOYEE_FIELD: emp["sys_id"],
                "contact_type": "self-service",
                "impact": str(impact),
                "urgency": str(urgency),
            }
            label = f"{emp.get(EMPLOYEE_ID_COL)} ({emp.get(EMPLOYEE_NAME_COL)})"
            if args.dry_run:
                print(f"[dry-run] {label}  [{platform}]  wanted P{wanted}  {short_desc}")
                continue
            inc = create_incident(payload)
            created += 1
            print(f"Created {inc['number']}  {label}  [{platform}]  "
                  f"wanted P{wanted}, ServiceNow priority = {inc.get('priority')}  {short_desc}")

    if not args.dry_run:
        print(f"\nDone. {created} incident(s) created.")


if __name__ == "__main__":
    main()