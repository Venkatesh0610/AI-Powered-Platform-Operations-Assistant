
import os
import requests
from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

INSTANCE = os.getenv("SNOW_INSTANCE_URL")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")

CATALOG_ITEM_SYS_ID = "1ba05475c3455310b781b275e4013155"

# Set False only when you are ready to create records.
DRY_RUN = False

session = requests.Session()
session.auth = (USERNAME, PASSWORD)
session.headers.update({
    "Accept": "application/json",
    "Content-Type": "application/json"
})


# --------------------------------------------------
# DUMMY SERVICE REQUEST DATA
# --------------------------------------------------

service_requests = [
    ("Rahul Sharma", "rahul@example.com", "Engineering", "Claude", "Add Access"),
    ("Priya Reddy", "priya@example.com", "Finance", "Perplexity", "Add Access"),
    ("Arjun Kumar", "arjun@example.com", "Finance", "NotebookLM", "Add Access"),
    ("Sneha Rao", "sneha@example.com", "Operations", "Claude", "Add Access"),
    ("Kiran Patel", "kiran@example.com", "Engineering", "Perplexity", "Add Access"),
    ("Divya Sharma", "divya@example.com", "Finance", "NotebookLM", "Add Access"),
    ("Vikram Singh", "vikram@example.com", "Operations", "Claude", "Remove Access"),
    ("Ananya Das", "ananya@example.com", "Finance", "Perplexity", "Remove Access"),
    ("Rohit Verma", "rohit@example.com", "Engineering", "NotebookLM", "Add Access"),
    ("Meera Nair", "meera@example.com", "Finance", "Claude", "Remove Access"),
    ("Sanjay Rao", "sanjay@example.com", "Engineering", "NotebookLM", "Add Access"),
    ("Pooja Reddy", "pooja@example.com", "Operations", "Perplexity", "Add Access")
]


def create_service_request(data):

    name, email, function, platform, request_type = data

    url = (
        f"{INSTANCE}/api/sn_sc/servicecatalog/items/"
        f"{CATALOG_ITEM_SYS_ID}/order_now"
    )

    payload = {
        "sysparm_quantity": "1",
        "variables": {
            "employee_name": name,
            "employee_email": email,
            "business_function": function,
            "ai_platform": platform,
            "request_type": request_type,
            "business_justification":
                f"Dummy POC request for {platform} access"
        }
    }

    if DRY_RUN:
        print(f"[DRY RUN] SR: {name} | {platform} | {request_type}")
        return

    response = session.post(url, json=payload, timeout=30)
    response.raise_for_status()

    result = response.json().get("result", {})

    print(
        f"Created SR: {result.get('number')} | "
        f"Employee: {name}"
    )


# --------------------------------------------------
# DUMMY INCIDENT DATA
# --------------------------------------------------

incidents = [
    ("Claude login issue", "User unable to log in to Claude.", "Claude"),
    ("Perplexity access denied", "User receives access denied message.", "Perplexity"),
    ("NotebookLM upload issue", "PDF upload fails in NotebookLM.", "NotebookLM"),
    ("Claude slow response", "Claude is taking too long to respond.", "Claude"),
    ("Perplexity search issue", "Search results are not loading.", "Perplexity"),
    ("NotebookLM login failure", "User cannot sign in to NotebookLM.", "NotebookLM"),
    ("Claude response error", "Claude displays an unexpected error.", "Claude"),
    ("Perplexity subscription issue", "User cannot access expected features.", "Perplexity"),
    ("NotebookLM source processing", "Uploaded document is not processing.", "NotebookLM"),
    ("Claude access removed", "User reports unexpected loss of access.", "Claude"),
    ("Perplexity page loading", "Perplexity dashboard is not loading.", "Perplexity"),
    ("NotebookLM performance issue", "NotebookLM is responding slowly.", "NotebookLM")
]


def create_incident(data, index):

    short_description, description, platform = data

    url = f"{INSTANCE}/api/now/table/incident"

    payload = {
        "short_description": short_description,
        "description": description,
        "category": "software",
        "impact": "3",
        "urgency": "3",
        "state": "1",
        "caller_id": "62826bf03710200044e0bfc8bcbe5df1",
        "work_notes":
            f"Dummy POC incident for {platform}. "
            "Platform: " + platform
    }

    if DRY_RUN:
        print(
            f"[DRY RUN] Incident {index}: "
            f"{platform} | {short_description}"
        )
        return

    response = session.post(url, json=payload, timeout=30)
    response.raise_for_status()

    result = response.json().get("result", {})

    print(
        f"Created Incident: {result.get('number')} | "
        f"{platform}"
    )


# --------------------------------------------------
# MAIN EXECUTION
# --------------------------------------------------

if not INSTANCE or not USERNAME or not PASSWORD:
    raise ValueError("Check ServiceNow credentials in .env")

print("\n========== SERVICE REQUESTS ==========")

for data in service_requests:
    create_service_request(data)

print("\n========== INCIDENTS ==========")

for index, data in enumerate(incidents, start=1):
    create_incident(data, index)

print("\n========== COMPLETED ==========")

if DRY_RUN:
    print("Dry run completed. No records were created.")
    print("Set DRY_RUN = False to create records.")
else:
    print("Dummy data creation completed.")
