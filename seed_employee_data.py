
import os
import requests
from dotenv import load_dotenv

load_dotenv()

# ServiceNow configuration
INSTANCE_URL = os.getenv("SNOW_INSTANCE_URL")
USERNAME = os.getenv("SNOW_USERNAME")
PASSWORD = os.getenv("SNOW_PASSWORD")

TABLE_NAME = "u_employee_master"

API_URL = f"{INSTANCE_URL}/api/now/table/{TABLE_NAME}"

HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json"
}

# Synthetic employee records

employees = [
    {
        "u_username": "Arjun Mehta",
        "u_email": "arjun.mehta@demo.com",
        "u_521id": "armmeh1",
        "u_business_function": "Engineering",
        "u_country": "India"
    },
    {
        "u_username": "Sneha Kapoor",
        "u_email": "sneha.kapoor@demo.com",
        "u_521id": "snekap1",
        "u_business_function": "Finance",
        "u_country": "India"
    },
    {
        "u_username": "Michael Brown",
        "u_email": "michael.brown@demo.com",
        "u_521id": "micbro1",
        "u_business_function": "Technology",
        "u_country": "USA"
    },
    {
        "u_username": "Kavya Nair",
        "u_email": "kavya.nair@demo.com",
        "u_521id": "kavnair1",
        "u_business_function": "Human Resources",
        "u_country": "India"
    },
    {
        "u_username": "Robert Taylor",
        "u_email": "robert.taylor@demo.com",
        "u_521id": "robtay1",
        "u_business_function": "Operations",
        "u_country": "UK"
    },
    {
        "u_username": "Divya Iyer",
        "u_email": "divya.iyer@demo.com",
        "u_521id": "diviye1",
        "u_business_function": "Marketing",
        "u_country": "India"
    },
    {
        "u_username": "James Anderson",
        "u_email": "james.anderson@demo.com",
        "u_521id": "jamand1",
        "u_business_function": "Consulting",
        "u_country": "USA"
    },
    {
        "u_username": "Neha Verma",
        "u_email": "neha.verma@demo.com",
        "u_521id": "nehver1",
        "u_business_function": "Finance",
        "u_country": "India"
    },
    {
        "u_username": "Daniel Wilson",
        "u_email": "daniel.wilson@demo.com",
        "u_521id": "danwil1",
        "u_business_function": "Engineering",
        "u_country": "Australia"
    },
    {
        "u_username": "Pooja Menon",
        "u_email": "pooja.menon@demo.com",
        "u_521id": "poomen1",
        "u_business_function": "Operations",
        "u_country": "India"
    },
    {
        "u_username": "William Davis",
        "u_email": "william.davis@demo.com",
        "u_521id": "wildəvis1",
        "u_business_function": "Technology",
        "u_country": "Canada"
    },
    {
        "u_username": "Ritika Sinha",
        "u_email": "ritika.sinha@demo.com",
        "u_521id": "ritsin1",
        "u_business_function": "Human Resources",
        "u_country": "India"
    },
    {
        "u_username": "Thomas Miller",
        "u_email": "thomas.miller@demo.com",
        "u_521id": "thomil1",
        "u_business_function": "Consulting",
        "u_country": "UK"
    },
    {
        "u_username": "Aishwarya Das",
        "u_email": "aishwarya.das@demo.com",
        "u_521id": "aisdas1",
        "u_business_function": "Marketing",
        "u_country": "India"
    },
    {
        "u_username": "Christopher Moore",
        "u_email": "christopher.moore@demo.com",
        "u_521id": "chrmoo1",
        "u_business_function": "Finance",
        "u_country": "USA"
    },
    {
        "u_username": "Sanjay Kumar",
        "u_email": "sanjay.kumar@demo.com",
        "u_521id": "sankum1",
        "u_business_function": "Engineering",
        "u_country": "India"
    },
    {
        "u_username": "Olivia Martin",
        "u_email": "olivia.martin@demo.com",
        "u_521id": "olimar1",
        "u_business_function": "Operations",
        "u_country": "Australia"
    },
    {
        "u_username": "Meera Krishnan",
        "u_email": "meera.krishnan@demo.com",
        "u_521id": "meekri1",
        "u_business_function": "Technology",
        "u_country": "India"
    },
    {
        "u_username": "George Thomas",
        "u_email": "george.thomas@demo.com",
        "u_521id": "geotha1",
        "u_business_function": "Consulting",
        "u_country": "Canada"
    },
    {
        "u_username": "Swati Joshi",
        "u_email": "swati.joshi@demo.com",
        "u_521id": "swa jos1",
        "u_business_function": "Human Resources",
        "u_country": "India"
    },
    {
        "u_username": "Benjamin Clark",
        "u_email": "benjamin.clark@demo.com",
        "u_521id": "bencla1",
        "u_business_function": "Engineering",
        "u_country": "USA"
    },
    {
        "u_username": "Nisha Gupta",
        "u_email": "nisha.gupta@demo.com",
        "u_521id": "nisgup1",
        "u_business_function": "Finance",
        "u_country": "India"
    },
    {
        "u_username": "Matthew Lewis",
        "u_email": "matthew.lewis@demo.com",
        "u_521id": "matlew1",
        "u_business_function": "Marketing",
        "u_country": "UK"
    },
    {
        "u_username": "Lakshmi Rao",
        "u_email": "lakshmi.rao@demo.com",
        "u_521id": "lakrao1",
        "u_business_function": "Operations",
        "u_country": "India"
    },
    {
        "u_username": "Joseph Walker",
        "u_email": "joseph.walker@demo.com",
        "u_521id": "joswal1",
        "u_business_function": "Technology",
        "u_country": "USA"
    },
    {
        "u_username": "Rohan Desai",
        "u_email": "rohan.desai@demo.com",
        "u_521id": "rohd es1",
        "u_business_function": "Consulting",
        "u_country": "India"
    },
    {
        "u_username": "Emily White",
        "u_email": "emily.white@demo.com",
        "u_521id": "emiwhi1",
        "u_business_function": "Human Resources",
        "u_country": "Australia"
    },
    {
        "u_username": "Anil Shetty",
        "u_email": "anil.shetty@demo.com",
        "u_521id": "anishe1",
        "u_business_function": "Engineering",
        "u_country": "India"
    },
    {
        "u_username": "Sophia Hall",
        "u_email": "sophia.hall@demo.com",
        "u_521id": "sophal1",
        "u_business_function": "Finance",
        "u_country": "Canada"
    },
    {
        "u_username": "Harish Patel",
        "u_email": "harish.patel@demo.com",
        "u_521id": "harpat1",
        "u_business_function": "Marketing",
        "u_country": "India"
    }
]



def employee_exists(email, employee_id):
    """Check whether an employee already exists."""

    params = {
        "sysparm_query": (
            f"u_email={email}^ORu_521id={employee_id}"
        ),
        "sysparm_limit": 2,
        "sysparm_fields": "sys_id,u_email,u_521id"
    }

    response = requests.get(
        API_URL,
        auth=(USERNAME, PASSWORD),
        headers=HEADERS,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    return response.json().get("result", [])


def insert_employee(employee):
    """Insert an employee into ServiceNow."""

    try:
        existing = employee_exists(
            employee["u_email"],
            employee["u_521id"]
        )

        if existing:
            print(
                f"SKIPPED: {employee['u_username']} "
                "- Email or 521 ID already exists"
            )
            return "skipped"

        response = requests.post(
            API_URL,
            auth=(USERNAME, PASSWORD),
            headers=HEADERS,
            json=employee,
            timeout=30
        )

        response.raise_for_status()

        print(f"INSERTED: {employee['u_username']}")
        return "success"

    except requests.exceptions.RequestException as error:
        print(f"FAILED: {employee['u_username']} - {error}")
        return "failed"


def main():

    if not all([INSTANCE_URL, USERNAME, PASSWORD]):
        print("Missing ServiceNow credentials in .env")
        return

    success = 0
    skipped = 0
    failed = 0

    print("\nEmployee Master Data Insertion")
    print("-" * 40)

    for employee in employees:

        result = insert_employee(employee)

        if result == "success":
            success += 1
        elif result == "skipped":
            skipped += 1
        else:
            failed += 1

    print("\nInsertion Summary")
    print("-" * 40)
    print(f"Successfully inserted : {success}")
    print(f"Skipped duplicates    : {skipped}")
    print(f"Failed                : {failed}")
    print(f"Total records         : {len(employees)}")


if __name__ == "__main__":
    main()
