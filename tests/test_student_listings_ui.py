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


def test_student_listings_requires_student_login():
    assert client.get("/listings").status_code == 401

    for username, password in (
        ("landlord", "land-dev"),
        ("admin", "admin-dev"),
    ):
        cookies = login(username, password)
        assert client.get("/listings", cookies=cookies).status_code == 403


def test_student_browse_shows_active_cards_and_filter_form():
    cookies = login("student", "stud-dev")
    response = client.get("/listings", cookies=cookies)

    assert response.status_code == 200
    assert "Verified Active Flat" in response.text
    assert "Pending Unit" not in response.text
    assert "st_augustine" in response.text
    assert "3500" in response.text
    assert "wifi,parking" in response.text
    assert "555-0100" in response.text
    assert "landlord@example.com" in response.text
    assert 'method="get"' in response.text
    assert 'name="area"' in response.text
    assert 'value="any"' in response.text
    assert 'value="st_augustine"' in response.text
    assert 'value="mount_hope"' in response.text
    assert 'name="max_price"' in response.text
    assert 'name="amenity"' in response.text


def test_student_browse_filters_and_empty_state():
    cookies = login("student", "stud-dev")
    response = client.get(
        "/listings",
        params={
            "area": "st_augustine",
            "max_price": 3600,
            "amenity": "wifi",
        },
        cookies=cookies,
    )

    assert response.status_code == 200
    assert "Verified Active Flat" in response.text
    assert 'value="st_augustine" selected' in response.text
    assert 'value="3600"' in response.text
    assert 'value="wifi"' in response.text

    empty_response = client.get(
        "/listings",
        params={"area": "any", "max_price": 1000},
        cookies=cookies,
    )
    assert empty_response.status_code == 200
    assert "No listings match your filters" in empty_response.text


@pytest.mark.parametrize(
    ("username", "password", "visible_link", "hidden_link"),
    [
        ("landlord", "land-dev", "/landlord/listings", "/listings"),
        ("admin", "admin-dev", "/admin", "/landlord/listings"),
        ("student", "stud-dev", "/listings", "/admin"),
    ],
)
def test_app_home_only_shows_role_specific_action(
    username, password, visible_link, hidden_link
):
    cookies = login(username, password)
    response = client.get("/app", cookies=cookies)

    assert response.status_code == 200
    assert f'href="http://testserver{visible_link}"' in response.text
    assert f'href="http://testserver{hidden_link}"' not in response.text
    assert "/docs" not in response.text
