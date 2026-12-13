"""
Create dummy Service Requests spread over three past months
(September, October and November 2026 - December is excluded).

3 SRs per month = 9 SRs in total.

How it works:
  1. Each SR is created with the catalog item's order_now API (this makes the REQ and RITM).
  2. The REQ and its RITM(s) are then back-dated by updating sys_created_on and opened_at,
     so monthly reports show them in the right month.
  3. The script reads the value back and warns if ServiceNow did not accept the old date.

Setup:
    pip install requests python-dotenv

.env file (same folder):
    SNOW_INSTANCE_URL=https://dev511457.service-now.com
    SNOW_USERNAME=admin
    SNOW_PASSWORD=your_password

Run:
    python create_monthly_service_requests.py     # DRY_RUN = True: prints only
    (set DRY_RUN = False below to create the records)
"""

import os
import sys

import requests
from dotenv import load_dotenv

load_dotenv()

INSTANCE = os.getenv("SNOW_INSTANCE_URL", "").rstrip("/")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")

CATALOG_ITEM_SYS_ID = "1ba05475c3455310b781b275e4013155"

# Set to False only when you are ready to create records.
DRY_RUN = False

if not (INSTANCE and USERNAME and PASSWORD):
    sys.exit("Check SNOW_INSTANCE_URL, SNOW_USERNAME and SNOW_PASSWORD in .env")

session = requests.Session()
session.auth = (USERNAME, PASSWORD)
session.headers.update({"Accept": "application/json", "Content-Type": "application/json"})

# --------------------------------------------------
# DUMMY SERVICE REQUESTS: 3 per month, Sep / Oct / Nov 2026
# (name, email, business function, platform, request type, created at in UTC)
# --------------------------------------------------

service_requests = [
    # ----- September 2026 -----
    ("Rahul Sharma", "rahul@example.com", "Engineering", "Claude",     "Add Access",    "2026-09-08 09:30:00"),
    ("Priya Reddy",  "priya@example.com", "Finance",     "Perplexity", "Add Access",    "2026-09-16 11:15:00"),
    ("Vikram Singh", "vikram@example.com", "Operations", "Claude",     "Remove Access", "2026-09-24 14:45:00"),

    # ----- October 2026 -----
    ("Arjun Kumar",  "arjun@example.com", "Finance",     "NotebookLM", "Add Access",    "2026-10-06 10:00:00"),
    ("Sneha Rao",    "sneha@example.com", "Operations",  "Claude",     "Add Access",    "2026-10-14 15:20:00"),
    ("Ananya Das",   "ananya@example.com", "Finance",    "Perplexity", "Remove Access", "2026-10-27 12:05:00"),

    # ----- September 2026 -----
    ("Kiran Patel",  "kiran@example.com", "Engineering", "Perplexity", "Add Access",    "2026-09-05 09:10:00"),
    ("Divya Sharma", "divya@example.com", "Finance",     "NotebookLM", "Add Access",    "2026-09-17 16:40:00"),
    ("Meera Nair",   "meera@example.com", "Finance",     "Claude",     "Remove Access", "2026-09-26 11:30:00"),
]


def order_service_request(name, email, function, platform, request_type):
    url = f"{INSTANCE}/api/sn_sc/servicecatalog/items/{CATALOG_ITEM_SYS_ID}/order_now"
    payload = {
        "sysparm_quantity": "1",
        "variables": {
            "employee_name": name,
            "employee_email": email,
            "business_function": function,
            "ai_platform": platform,
            "request_type": request_type,
            "business_justification": f"Dummy POC request for {platform} access",
        },
    }
    r = session.post(url, json=payload, timeout=30)
    r.raise_for_status()
    return r.json().get("result", {})


def backdate(table, sys_id, created_at):
    """Set created / opened date on a record. Returns True if ServiceNow kept the date."""
    r = session.patch(
        f"{INSTANCE}/api/now/table/{table}/{sys_id}",
        params={"sysparm_fields": "sys_created_on,opened_at"},
        json={"sys_created_on": created_at, "opened_at": created_at},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["result"].get("sys_created_on") == created_at


def get_ritm_ids(request_sys_id):
    r = session.get(
        f"{INSTANCE}/api/now/table/sc_req_item",
        params={"sysparm_query": f"request={request_sys_id}", "sysparm_fields": "sys_id"},
        timeout=30,
    )
    r.raise_for_status()
    return [row["sys_id"] for row in r.json()["result"]]


def main():
    print(f"\n{len(service_requests)} service requests (Sep, Oct, Nov 2026)\n")
    warnings = 0

    for name, email, function, platform, request_type, created_at in service_requests:
        label = f"{created_at[:10]} | {name} | {function} | {platform} | {request_type}"

        if DRY_RUN:
            print(f"[DRY RUN] {label}")
            continue

        result = order_service_request(name, email, function, platform, request_type)
        req_sys_id = result.get("sys_id") or result.get("request_id")
        req_number = result.get("number") or result.get("request_number")

        ok = backdate("sc_request", req_sys_id, created_at)
        for ritm_id in get_ritm_ids(req_sys_id):
            ok = backdate("sc_req_item", ritm_id, created_at) and ok

        status = "back-dated" if ok else "WARNING: date not changed"
        if not ok:
            warnings += 1
        print(f"Created {req_number} | {label} | {status}")

    print()
    if DRY_RUN:
        print("Dry run completed. No records were created.")
        print("Set DRY_RUN = False to create records.")
    elif warnings:
        print(f"Done, but {warnings} record(s) kept today's date. "
              "See the back-dating note from Claude for the fallback.")
    else:
        print("Done. All service requests were created and back-dated.")


if __name__ == "__main__":
    main()