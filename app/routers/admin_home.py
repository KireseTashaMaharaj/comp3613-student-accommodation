from fastapi import Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AdminDep
from app.dependencies.session import SessionDep
from app.models.listing import Listing
from app.models.listing_status_change import ListingStatusChange
from app.models.user import User
from app.repositories.user import UserRepository
from app.services import listings
from app.utilities.flash import flash

from . import router, templates


@router.get("/admin", response_class=HTMLResponse)
async def admin_home_view(
    request: Request,
    user: AdminDep,
    db: SessionDep,
):
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "user": user
        }
    )


@router.get("/admin/listings", response_class=HTMLResponse)
async def admin_listings_view(
    request: Request,
    user: AdminDep,
    db: SessionDep,
):
    landlord_users = {
        landlord.id: landlord.display_name or landlord.username
        for landlord in UserRepository(db).get_all_users()
        if landlord.role == "landlord"
    }
    all_listings = listings.list_all()
    all_listings.sort(
        key=lambda listing: (listing["status"] != "pending", listing["id"])
    )
    for listing in all_listings:
        listing["landlord"] = landlord_users.get(
            listing["landlord_id"], "Unknown landlord"
        )

    return templates.TemplateResponse(
        request=request,
        name="admin-listings.html",
        context={
            "user": user,
            "listings": all_listings,
        },
    )


@router.get(
    "/admin/listings/{listing_id}/history",
    response_class=HTMLResponse,
)
async def admin_listing_history_view(
    request: Request,
    listing_id: int,
    user: AdminDep,
    db: SessionDep,
):
    listing = db.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    rows = db.exec(
        select(ListingStatusChange, User)
        .outerjoin(User, ListingStatusChange.actor_id == User.id)
        .where(ListingStatusChange.listing_id == listing_id)
        .order_by(ListingStatusChange.id)
    ).all()
    history = [
        {
            "old_status": change.old_status,
            "new_status": change.new_status,
            "changed_by": (
                actor.display_name or actor.username
                if actor is not None
                else "Unknown user"
            ),
            "changed_at": change.changed_at,
            "reason": change.reason,
        }
        for change, actor in rows
    ]

    return templates.TemplateResponse(
        request=request,
        name="admin-listing-history.html",
        context={
            "user": user,
            "listing": listing,
            "history": history,
        },
    )


@router.post("/admin/listings/{listing_id}/transition")
async def admin_listing_transition(
    request: Request,
    listing_id: int,
    user: AdminDep,
    action: str = Form(),
    reason: str = Form(default=""),
):
    if action == "reject" and not reason.strip():
        flash(request, "A reason is required to reject a listing.", "danger")
    else:
        result = listings.transition(
            user.id,
            listing_id,
            action,
            reason=reason if action == "reject" else None,
        )
        if result.get("ok"):
            success_messages = {
                "provisionally_accept": "Listing provisionally accepted.",
                "verify": "Listing verified successfully.",
                "reject": "Listing rejected successfully.",
                "suspend": "Listing suspended successfully.",
                "reinstate": "Listing reinstated successfully.",
            }
            flash(
                request,
                success_messages.get(action, "Listing updated successfully."),
                "success",
            )
        else:
            flash(request, result.get("error", "Could not update listing"), "danger")

    return RedirectResponse(
        url=request.url_for("admin_listings_view"),
        status_code=status.HTTP_303_SEE_OTHER,
    )
