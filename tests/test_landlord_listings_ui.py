import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed


client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_seed():
    seed(reset=True)


def login(username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )
    assert response.status_code == 303
    return response.cookies


def test_landlord_listings_requires_login():
    response = client.get("/landlord/listings")
    assert response.status_code == 401


def test_student_cannot_open_landlord_listings():
    cookies = login("student", "stud-dev")
    response = client.get("/landlord/listings", cookies=cookies)
    assert response.status_code == 403


def test_landlord_page_shows_only_their_listings():
    cookies = login("landlord", "land-dev")
    response = client.get("/landlord/listings", cookies=cookies)

    assert response.status_code == 200
    assert "Verified Active Flat" in response.text
    assert "Pending Unit" in response.text
    assert "My listings" in response.text


def test_landlord_page_has_submit_form():
    cookies = login("landlord", "land-dev")
    response = client.get("/landlord/listings", cookies=cookies)

    assert response.status_code == 200
    assert 'name="title"' in response.text
    assert 'name="area"' in response.text
    assert 'value="st_augustine"' in response.text
    assert 'value="mount_hope"' in response.text
    assert 'name="price"' in response.text
    assert 'name="amenities"' in response.text
    assert 'name="contact_phone"' in response.text
    assert 'name="contact_email"' in response.text


def test_submit_listing_creates_listing_for_landlord():
    cookies = login("landlord", "land-dev")
    response = client.post(
        "/landlord/listings",
        cookies=cookies,
        data={
            "title": "Test Student Apartment",
            "area": "st_augustine",
            "price": "4200",
            "amenities": "wifi, parking",
            "contact_phone": "555-0199",
            "contact_email": "test@example.com",
        },
        follow_redirects=False,
    )

    assert response.status_code == 303

    page = client.get("/landlord/listings", cookies=cookies)
    assert "Test Student Apartment" in page.text
    assert "Listing submitted successfully." in page.text


def test_transition_success_shows_flash():
    cookies = login("landlord", "land-dev")
    page = client.get("/landlord/listings", cookies=cookies)

    assert 'value="activate"' in page.text
    assert 'value="deactivate"' in page.text
    assert 'value="resubmit"' in page.text

    transition = client.post(
        "/landlord/listings/1/transition",
        cookies=cookies,
        data={"action": "deactivate"},
        follow_redirects=False,
    )
    assert transition.status_code == 303

    result = client.get("/landlord/listings", cookies=cookies)
    assert "Listing deactivated successfully." in result.text


def test_transition_error_shows_service_message():
    cookies = login("landlord", "land-dev")
    transition = client.post(
        "/landlord/listings/2/transition",
        cookies=cookies,
        data={"action": "activate"},
        follow_redirects=False,
    )
    assert transition.status_code == 303

    result = client.get("/landlord/listings", cookies=cookies)
    assert "cannot activate a listing that is pending" in result.text
