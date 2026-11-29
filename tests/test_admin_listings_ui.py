import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.database import engine
from app.main import app
from app.models.listing import Listing
from app.models.listing_status_change import ListingStatusChange
from app.routers import admin_home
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


def test_admin_listings_requires_login():
    response = client.get("/admin/listings")
    assert response.status_code == 401


def test_non_admin_cannot_open_admin_listings():
    cookies = login("student", "stud-dev")
    response = client.get("/admin/listings", cookies=cookies)
    assert response.status_code == 401


def test_admin_listings_shows_all_rows_and_pending_first():
    cookies = login("admin", "admin-dev")
    response = client.get("/admin/listings", cookies=cookies)

    assert response.status_code == 200
    assert response.text.index("Pending Unit") < response.text.index(
        "Verified Active Flat"
    )
    assert "Landlord One" in response.text
    assert "mount_hope" in response.text
    assert "st_augustine" in response.text
    assert "2800" in response.text
    assert "3500" in response.text
    assert "/admin/listings/1/history" in response.text
    assert "/admin/listings/2/history" in response.text
    for action in (
        "provisionally_accept",
        "verify",
        "reject",
        "suspend",
        "reinstate",
    ):
        assert f'value="{action}"' in response.text
    assert 'name="reason"' in response.text


def test_admin_home_links_to_review_listings():
    cookies = login("admin", "admin-dev")
    response = client.get("/admin", cookies=cookies)
    assert response.status_code == 200
    assert 'href="http://testserver/admin/listings">Review listings</a>' in response.text
    assert 'href="http://testserver/admin/listings">All listings</a>' in response.text
    assert "/docs" not in response.text


def test_admin_history_page_shows_every_status_change():
    with Session(engine) as db:
        listing = db.exec(
            select(Listing).where(Listing.title == "Pending Unit")
        ).one()
        db.add_all(
            [
                ListingStatusChange(
                    listing_id=listing.id,
                    old_status="pending",
                    new_status="provisionally_accepted",
                    actor_id=1,
                    changed_at="2026-01-02T03:04:05+00:00",
                    reason="Documents received",
                ),
                ListingStatusChange(
                    listing_id=listing.id,
                    old_status="provisionally_accepted",
                    new_status="rejected",
                    actor_id=4,
                    changed_at="2026-01-03T04:05:06+00:00",
                    reason="Missing safety documents",
                ),
            ]
        )
        db.commit()
        listing_id = listing.id

    cookies = login("admin", "admin-dev")
    response = client.get(
        f"/admin/listings/{listing_id}/history",
        cookies=cookies,
    )

    assert response.status_code == 200
    first_change = response.text.index("Documents received")
    second_change = response.text.index("Missing safety documents")
    assert first_change < second_change
    assert "pending" in response.text
    assert "provisionally_accepted" in response.text
    assert "rejected" in response.text
    assert "Campus Admin" in response.text
    assert "Landlord One" in response.text
    assert "2026-01-02T03:04:05+00:00" in response.text
    assert "2026-01-03T04:05:06+00:00" in response.text


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("provisionally_accept", ""),
        ("verify", ""),
        ("reject", "missing documents"),
        ("suspend", ""),
        ("reinstate", ""),
    ],
)
def test_admin_transition_route_calls_service_and_shows_success(
    monkeypatch, action, reason
):
    cookies = login("admin", "admin-dev")
    calls = []

    def fake_transition(actor_id, listing_id, requested_action, reason=None):
        calls.append((actor_id, listing_id, requested_action, reason))
        return {"ok": True}

    monkeypatch.setattr(admin_home.listings, "transition", fake_transition)
    response = client.post(
        "/admin/listings/1/transition",
        cookies=cookies,
        data={"action": action, "reason": reason},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"].endswith("/admin/listings")
    assert len(calls) == 1
    assert calls[0][1:] == (
        1,
        action,
        reason if action == "reject" else None,
    )
    result = client.get("/admin/listings", cookies=cookies)
    assert "success" in result.text


def test_reject_without_reason_does_not_call_transition(monkeypatch):
    cookies = login("admin", "admin-dev")

    def unexpected_transition(*args, **kwargs):
        pytest.fail("transition should not be called without a rejection reason")

    monkeypatch.setattr(admin_home.listings, "transition", unexpected_transition)
    response = client.post(
        "/admin/listings/1/transition",
        cookies=cookies,
        data={"action": "reject", "reason": "  "},
        follow_redirects=False,
    )

    assert response.status_code == 303
    result = client.get("/admin/listings", cookies=cookies)
    assert "A reason is required to reject a listing." in result.text
    assert "alert-danger" in result.text


def test_admin_transition_service_error_shows_error_flash(monkeypatch):
    cookies = login("admin", "admin-dev")
    monkeypatch.setattr(
        admin_home.listings,
        "transition",
        lambda *args, **kwargs: {"ok": False, "error": "cannot verify listing"},
    )
    response = client.post(
        "/admin/listings/1/transition",
        cookies=cookies,
        data={"action": "verify"},
        follow_redirects=False,
    )

    assert response.status_code == 303
    result = client.get("/admin/listings", cookies=cookies)
    assert "cannot verify listing" in result.text
    assert "alert-danger" in result.text
