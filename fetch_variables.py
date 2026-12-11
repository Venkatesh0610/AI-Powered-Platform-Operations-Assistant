
import os
import requests
from dotenv import load_dotenv

load_dotenv()

INSTANCE_URL = os.getenv("SNOW_INSTANCE_URL")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")

session = requests.Session()
session.auth = (USERNAME, PASSWORD)
session.headers.update({"Accept": "application/json"})


def get_record(table, sys_id):
    url = f"{INSTANCE_URL}/api/now/table/{table}/{sys_id}"

    response = session.get(url, timeout=30)
    response.raise_for_status()

    return response.json()["result"]


def get_records(table, params):
    url = f"{INSTANCE_URL}/api/now/table/{table}"

    response = session.get(
        url,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json()["result"]


def get_catalog_variables(ritm_number):

    # Step 1: Get the requested item
    records = get_records(
        "sc_req_item",
        {
            "sysparm_query": f"number={ritm_number}",
            "sysparm_limit": 1,
            "sysparm_fields": "sys_id,number"
        }
    )

    if not records:
        print("Requested item not found.")
        return

    ritm_sys_id = records[0]["sys_id"]

    # Step 2: Find variable relationships
    relations = get_records(
        "sc_item_option_mtom",
        {
            "sysparm_query": f"request_item={ritm_sys_id}",
            "sysparm_fields": "sc_item_option",
            "sysparm_limit": 100
        }
    )

    print(f"\nVariables for {ritm_number}")
    print("-" * 50)

    if not relations:
        print("No catalog variable records found.")
        return

    # Step 3: Fetch each variable's value and label
    for relation in relations:

        option_id = relation["sc_item_option"]["value"]

        option = get_record(
            "sc_item_option",
            option_id
        )
        # print(option)
        variable_id = option["item_option_new"]["value"]

        variable = get_record(
            "item_option_new",
            variable_id
        )

        label = variable.get("question_text") or variable.get("name")

        print(f"{label}: {option.get('value')}")


if __name__ == "__main__":

    ritm_number = input("Enter RITM number: ").strip()

    get_catalog_variables(ritm_number)
