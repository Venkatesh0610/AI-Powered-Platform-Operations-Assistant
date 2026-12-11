"""LLM extraction and ServiceNow Employee Master lookup for access ID files."""
import json
import os
import re
import requests
from dotenv import load_dotenv

from snow_connector import INSTANCE, USERNAME, PASSWORD, session

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
EMPLOYEE_TABLE = "u_employee_master"

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def extract_employee_references(manager_text: str) -> list[dict]:
    """Ask Groq to understand the message and invoke the employee lookup tool."""
    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY is missing from your .env file.")
    if not manager_text or not manager_text.strip():
        raise ValueError("Paste the manager's message first.")

    tools = [{
        "type": "function",
        "function": {
            "name": "lookup_employee_master",
            "description": (
                "Look up employees in the ServiceNow Employee Master table. "
                "Call this after extracting the email address and/or 521 ID "
                "for each employee mentioned in the manager's message. "
                "Never invent identifiers."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "employees": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "email": {"type": "string"},
                                "521id": {"type": "string"},
                                "name": {"type": "string"},
                                "platform": {"type": "string"},
                                "request_type": {"type": "string"}
                            },
                            "required": ["email", "521id", "name", "platform", "request_type"],
                            "additionalProperties": False
                        }
                    }
                },
                "required": ["employees"],
                "additionalProperties": False
            }
        }
    }]
    system_prompt = """
You are an employee access-request assistant.
Read the manager's message and call the lookup_employee_master tool exactly once
with all distinct employees mentioned.
Copy email addresses and 521 IDs exactly as written.
Identify the AI platform(s) requested (Claude, Perplexity, NotebookLM).
If multiple platforms are requested, create a separate employee entry for each
employee-platform combination. Use the canonical platform spelling.
Set request_type to "Remove Access" only when removal is explicitly requested;
otherwise use "Add Access". Use an empty string for platform only if none is stated.
Do not invent, infer, complete, or fabricate identifiers.
Do not include the manager's email unless the manager is also an employee
requesting access. Do not include the manager's contact details or unrelated contacts.
If a person is mentioned by name only, include the name with empty email
and 521id so the application can flag that person for manual review.
"""
    payload = {
        "model": GROQ_MODEL,
        "temperature": 0,
        "tool_choice": "required",
        "tools": tools,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": manager_text.strip()}
        ]
    }
    response = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json=payload,
        timeout=60
    )
    response.raise_for_status()
    message = response.json()["choices"][0]["message"]
    tool_calls = message.get("tool_calls") or []
    if not tool_calls:
        raise ValueError("The AI did not call the Employee Master lookup tool.")

    # Only the advertised lookup tool is accepted.
    tool_call = next(
        (call for call in tool_calls
         if call.get("function", {}).get("name") == "lookup_employee_master"),
        None
    )
    if not tool_call:
        raise ValueError("The AI requested an unsupported tool.")
    arguments = json.loads(tool_call["function"]["arguments"])
    employees = arguments.get("employees", [])
    if not isinstance(employees, list):
        raise ValueError("The AI tool call did not contain a valid employee list.")

    cleaned = []
    seen = set()
    for item in employees:
        if not isinstance(item, dict):
            continue
        email = str(item.get("email") or "").strip().lower()
        employee_id = str(item.get("521id") or "").strip()
        name = str(item.get("name") or "").strip()
        platform = str(item.get("platform") or "").strip()
        request_type = str(item.get("request_type") or "Add Access").strip()
        platform_key = re.sub(r"[^a-z]", "", platform.lower())
        platform = {
            "claude": "Claude",
            "perplexity": "Perplexity",
            "notebooklm": "NotebookLM",
        }.get(platform_key, platform)
        request_type = "Remove Access" if "remove" in request_type.lower() else "Add Access"
        key = (email, employee_id, name.lower(), platform.lower(), request_type.lower())
        if not any((email, employee_id, name, platform)) or key in seen:
            continue
        seen.add(key)
        cleaned.append({
            "email": email, "521id": employee_id, "name": name,
            "platform": platform, "request_type": request_type
        })
    if not cleaned:
        raise ValueError("No employee references were found in the manager's message.")
    return cleaned


def _get_master_matches(field: str, value: str) -> list[dict]:
    """Read matching employee rows from the ServiceNow master table."""
    if not all([INSTANCE, USERNAME, PASSWORD]):
        raise ValueError("ServiceNow connection settings are missing from .env.")
    if field not in {"u_email", "u_521id"}:
        raise ValueError("Unsupported employee lookup field.")

    records = []
    query = f"{field}={value}"
    params = {
        "sysparm_query": query,
        "sysparm_fields": "sys_id,u_username,u_email,u_521id,u_business_function,u_country",
        "sysparm_limit": 10
    }
    response = session.get(
        f"{INSTANCE}/api/now/table/{EMPLOYEE_TABLE}",
        params=params,
        timeout=30
    )
    response.raise_for_status()
    records.extend(response.json().get("result", []))
    return records


def resolve_employee(reference: dict) -> dict:
    """Resolve one extracted person against Employee Master, failing closed."""
    email = reference.get("email", "").strip().lower()
    employee_id = reference.get("521id", "").strip()
    name = reference.get("name", "").strip()

    if email and not EMAIL_RE.match(email):
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "Invalid email format."}
    if employee_id and not re.match(r"^[A-Za-z0-9_-]{1,50}$", employee_id):
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "Invalid 521 ID format."}
    if not email and not employee_id:
        return {"status": "Needs review", "provided_email": "",
                "provided_521id": "", "name": name,
                "reason": "No email or 521 ID was provided; cannot safely identify the employee."}

    lookup_field = "u_email" if email else "u_521id"
    lookup_value = email if email else employee_id
    try:
        matches = _get_master_matches(lookup_field, lookup_value)
    except requests.RequestException as exc:
        raise RuntimeError(f"ServiceNow employee lookup failed: {exc}") from exc

    if len(matches) == 0:
        return {"status": "Not found", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "No matching employee in Employee Master."}
    if len(matches) > 1:
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "Multiple master records matched; manual review is required."}

    employee = matches[0]
    master_email = str(employee.get("u_email") or "").strip().lower()
    master_id = str(employee.get("u_521id") or "").strip()

    if email and master_email != email:
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "The returned email did not exactly match the requested email."}
    if employee_id and master_id != employee_id:
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "Provided 521 ID conflicts with the Employee Master record."}
    if not master_id:
        return {"status": "Needs review", "provided_email": email,
                "provided_521id": employee_id, "name": name,
                "reason": "Employee Master record has no 521 ID."}

    return {
        "status": "Resolved",
        "username": employee.get("u_username", ""),
        "email": master_email,
        "521id": master_id,
        "business_function": employee.get("u_business_function", ""),
        "country": employee.get("u_country", ""),
        "reason": ""
    }


def process_manager_message(manager_text: str) -> list[dict]:
    """Extract references with Groq, then resolve each through ServiceNow."""
    references = extract_employee_references(manager_text)
    results = []
    for ref in references:
        result = resolve_employee(ref)
        result["platform"] = ref.get("platform", "")
        result["request_type"] = ref.get("request_type", "Add Access")
        results.append(result)
    return results
