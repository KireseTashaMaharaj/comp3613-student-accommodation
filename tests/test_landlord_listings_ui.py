import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.database import engine
from app.main import app
from app.models.listing import Listing
from app.models.listing_status_change import ListingStatusChange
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


def test_landlord_page_shows_reason_for_rejected_listing():
    with Session(engine) as db:
        listing = db.exec(
            select(Listing).where(Listing.title == "Pending Unit")
        ).one()
        listing.status = "rejected"
        db.add(listing)
        db.add(
            ListingStatusChange(
                listing_id=listing.id,
                old_status="pending",
                new_status="rejected",
                actor_id=1,
                changed_at="2026-01-02T03:04:05+00:00",
                reason="Missing safety documents",
            )
        )
        db.commit()

    cookies = login("landlord", "land-dev")
    response = client.get("/landlord/listings", cookies=cookies)

    assert response.status_code == 200
    assert "Rejection reason: Missing safety documents" in response.text


def test_landlord_can_edit_own_listing_without_changing_status_or_history():
    with Session(engine) as db:
        listing = db.exec(
            select(Listing).where(Listing.title == "Pending Unit")
        ).one()
        listing.status = "rejected"
        db.add(listing)
        db.add(
            ListingStatusChange(
                listing_id=listing.id,
                old_status="pending",
                new_status="rejected",
                actor_id=1,
                reason="Missing safety documents",
            )
        )
        db.commit()
        listing_id = listing.id

    cookies = login("landlord", "land-dev")
    listings_page = client.get("/landlord/listings", cookies=cookies)
    assert f"/landlord/listings/{listing_id}/edit" in listings_page.text

    edit_page = client.get(
        f"/landlord/listings/{listing_id}/edit",
        cookies=cookies,
    )
    assert edit_page.status_code == 200
    assert 'name="photos"' in edit_page.text
    assert 'value="Pending Unit"' in edit_page.text

    response = client.post(
        f"/landlord/listings/{listing_id}/edit",
        cookies=cookies,
        data={
            "title": "Updated Unit",
            "area": "st_augustine",
            "price": "3100",
            "amenities": "wifi, laundry",
            "contact_phone": "555-0123",
            "contact_email": "updated@example.com",
            "photos": "front.jpg, kitchen.jpg",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    with Session(engine) as db:
        updated = db.get(Listing, listing_id)
        changes = db.exec(
            select(ListingStatusChange).where(
                ListingStatusChange.listing_id == listing_id
            )
        ).all()
        assert updated is not None
        assert updated.title == "Updated Unit"
        assert updated.area == "st_augustine"
        assert updated.price == 3100
        assert updated.amenities == "wifi, laundry"
        assert updated.contact_phone == "555-0123"
        assert updated.contact_email == "updated@example.com"
        assert updated.photos == "front.jpg, kitchen.jpg"
        assert updated.status == "rejected"
        assert len(changes) == 1


def test_landlord_cannot_edit_another_landlords_listing():
    cookies = login("landlord2", "land-dev")
    response = client.get("/landlord/listings/1/edit", cookies=cookies)
    assert response.status_code == 404

    response = client.post(
        "/landlord/listings/1/edit",
        cookies=cookies,
        data={
            "title": "Unauthorized edit",
            "area": "mount_hope",
            "price": "1",
            "amenities": "",
            "contact_phone": "555-0100",
            "contact_email": "attacker@example.com",
            "photos": "",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    with Session(engine) as db:
        listing = db.get(Listing, 1)
        assert listing is not None
        assert listing.title == "Verified Active Flat"
