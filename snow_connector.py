
import os
import requests
from dotenv import load_dotenv

load_dotenv()

INSTANCE = os.getenv("SNOW_INSTANCE_URL", "").rstrip("/")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")
CATALOG_ID = os.getenv("SNOW_CATALOG_ITEM_SYS_ID")

session = requests.Session()
session.auth = (USERNAME, PASSWORD)
session.headers.update({"Accept": "application/json"})


def get_records(table, params=None):
    """Fetch all matching records, handling ServiceNow pagination."""

    url = f"{INSTANCE}/api/now/table/{table}"
    params = params.copy() if params else {}
    params.setdefault("sysparm_limit", 100)
    params.setdefault("sysparm_offset", 0)

    records = []

    while True:
        response = session.get(
            url, params=params, timeout=45
        )
        response.raise_for_status()

        batch = response.json().get("result", [])
        records.extend(batch)

        if len(batch) < int(params["sysparm_limit"]):
            break

        params["sysparm_offset"] += int(params["sysparm_limit"])

    return records


def get_variable_definition(variable_id, cache):
    """Get the label/name for a catalog variable."""

    if variable_id in cache:
        return cache[variable_id]

    response = session.get(
        f"{INSTANCE}/api/now/table/item_option_new/{variable_id}",
        timeout=30
    )
    response.raise_for_status()

    definition = response.json().get("result", {})

    label = (
        definition.get("question_text")
        or definition.get("name")
        or variable_id
    )

    cache[variable_id] = label
    return label


def get_ritm_variables(ritm_sys_id, definition_cache):
    """Fetch catalog variable values belonging to one RITM."""

    # Find the relationship between RITM and its variable records
    links = get_records(
        "sc_item_option_mtom",
        {
            "sysparm_query": f"request_item={ritm_sys_id}",
            "sysparm_fields": "sc_item_option"
        }
    )

    variables = {}

    for link in links:
        option_ref = link.get("sc_item_option", {})
        option_id = (
            option_ref.get("value")
            if isinstance(option_ref, dict)
            else option_ref
        )

        if not option_id:
            continue

        # Fetch the actual stored variable value
        response = session.get(
            f"{INSTANCE}/api/now/table/sc_item_option/{option_id}",
            timeout=30
        )
        response.raise_for_status()

        option = response.json().get("result", {})

        variable_ref = option.get("item_option_new", {})
        variable_id = (
            variable_ref.get("value")
            if isinstance(variable_ref, dict)
            else variable_ref
        )

        if not variable_id:
            continue

        label = get_variable_definition(
            variable_id, definition_cache
        )

        value = option.get("value", "")

        # Store both the human-readable label and value
        variables[label] = value

    return variables


def normalize_label(label):
    """Convert catalog question labels into consistent column names."""

    text = str(label).lower().strip()

    aliases = {
        "employee name": "employee_name",
        "employee email": "employee_email",
        "business function": "business_function",
        "ai platform": "platform",
        "request type": "request_type",
        "business justification": "justification"
    }

    return aliases.get(
        text,
        text.replace(" ", "_")
    )


def fetch_all_ai_requests():
    """Fetch every RITM belonging to the configured catalog item."""

    if not all([INSTANCE, USERNAME, PASSWORD, CATALOG_ID]):
        raise ValueError("Missing ServiceNow configuration in .env")

    query = f"cat_item={CATALOG_ID}^ORDERBYDESCsys_created_on"

    ritms = get_records(
        "sc_req_item",
        {
            "sysparm_query": query,
            "sysparm_display_value": "true",
            "sysparm_fields": (
                "sys_id,number,request,cat_item,short_description,"
                "state,approval,stage,requested_for,opened_at,"
                "sys_created_on,closed_at,assigned_to"
            )
        }
    )

    definition_cache = {}
    all_rows = []

    for ritm in ritms:
        variables = get_ritm_variables(
            ritm["sys_id"], definition_cache
        )

        row = {
            "ritm_sys_id": ritm.get("sys_id", ""),
            "ritm_number": ritm.get("number", ""),
            "request_number": ritm.get("request", ""),
            "short_description": ritm.get("short_description", ""),
            "state": ritm.get("state", ""),
            "approval": ritm.get("approval", ""),
            "stage": ritm.get("stage", ""),
            "requested_for": ritm.get("requested_for", ""),
            "created_on": ritm.get("sys_created_on", ""),
            "opened_at": ritm.get("opened_at", ""),
            "closed_at": ritm.get("closed_at", "")
        }

        for label, value in variables.items():
            row[normalize_label(label)] = value

        all_rows.append(row)

    return all_rows


def fetch_inquiry_help_incidents():
    """Fetch incidents whose ServiceNow category is Inquiry / Help (choice value: inquiry)."""
    if not all([INSTANCE, USERNAME, PASSWORD]):
        raise ValueError("Missing ServiceNow configuration in .env")

    query = "category=inquiry^categoryISNOTEMPTY^ORDERBYDESCsys_created_on"
    fields = (
        "sys_id,number,caller_id,priority,sys_created_on,short_description,"
        "description,category,subcategory,state,closed_at,assignment_group,"
        "assigned_to,business_service,cmdb_ci"
    )
    return get_records(
        "incident",
        {
            "sysparm_query": query,
            "sysparm_display_value": "true",
            "sysparm_fields": fields,
            "sysparm_limit": 1000,
        }
    )
