
import os
import requests
from dotenv import load_dotenv

load_dotenv()

# ServiceNow configuration
INSTANCE_URL = os.getenv("SNOW_INSTANCE_URL")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")


def get_service_request(request_number):

    # Determine the table based on the record number
    if request_number.startswith("REQ"):
        table = "sc_request"

    elif request_number.startswith("RITM"):
        table = "sc_req_item"

    else:
        raise ValueError("Enter a valid REQ or RITM number")

    url = f"{INSTANCE_URL}/api/now/table/{table}"

    params = {
        "sysparm_query": f"number={request_number}",
        "sysparm_display_value": "true",
        "sysparm_limit": 1
    }

    headers = {
        "Accept": "application/json"
    }

    response = requests.get(
        url,
        auth=(USERNAME, PASSWORD),
        headers=headers,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    records = response.json().get("result", [])

    if not records:
        print("No matching request found.")
        return None

    return records[0]


if __name__ == "__main__":

    request_number = input("Enter your REQ or RITM number: ").strip()

    request_data = get_service_request(request_number)

    if request_data:
        print("\nServiceNow Request Details")
        print("-" * 40)

        for key, value in request_data.items():
            print(f"{key}: {value}")
