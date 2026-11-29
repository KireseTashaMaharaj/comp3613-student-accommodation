from fastapi import Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import select

from app.dependencies.auth import AuthDep
from app.dependencies.session import SessionDep
from app.models.listing_status_change import ListingStatusChange
from app.services import listings
from app.utilities.flash import flash

from . import router, templates


@router.get("/app", response_class=HTMLResponse)
async def user_home_view(
    request: Request,
    user: AuthDep,
    db:SessionDep
):
    return templates.TemplateResponse(
        request=request, 
        name="app.html",
        context={
            "user": user
        }
    )


@router.get("/listings", response_class=HTMLResponse)
async def student_listings_view(
    request: Request,
    user: AuthDep,
    area: str | None = None,
    max_price: int | None = None,
    amenity: str | None = None,
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Student access required")

    result = listings.browse_for_students(
        user.id,
        area=None if area in (None, "", "any") else area,
        max_price=max_price,
        amenity=amenity,
    )
    if not result.get("ok"):
        raise HTTPException(status_code=403, detail=result.get("error"))

    return templates.TemplateResponse(
        request=request,
        name="student-listings.html",
        context={
            "user": user,
            "listings": result["listings"],
            "area": area or "any",
            "max_price": max_price,
            "amenity": amenity or "",
        },
    )


@router.get("/landlord/listings", response_class=HTMLResponse)
async def landlord_listings_view(
    request: Request,
    user: AuthDep,
    db: SessionDep,
):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    all_listings = listings.list_all()
    landlord_listings = [
        listing for listing in all_listings
        if listing["landlord_id"] == user.id
    ]
    listing_ids = [listing["id"] for listing in landlord_listings]
    status_changes = db.exec(
        select(ListingStatusChange)
        .where(ListingStatusChange.listing_id.in_(listing_ids))
        .order_by(ListingStatusChange.id)
    ).all()
    latest_changes = {
        change.listing_id: change for change in status_changes
    }
    for listing in landlord_listings:
        latest_change = latest_changes.get(listing["id"])
        listing["rejection_reason"] = (
            latest_change.reason
            if listing["status"] == "rejected"
            and latest_change is not None
            and latest_change.new_status == "rejected"
            else ""
        )

    return templates.TemplateResponse(
        request=request,
        name="landlord-listings.html",
        context={
            "user": user,
            "listings": landlord_listings,
        },
    )


@router.get(
    "/landlord/listings/{listing_id}/edit",
    response_class=HTMLResponse,
)
async def landlord_listing_edit_view(
    request: Request,
    listing_id: int,
    user: AuthDep,
):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    listing = next(
        (
            item
            for item in listings.list_all()
            if item["id"] == listing_id and item["landlord_id"] == user.id
        ),
        None,
    )
    if listing is None:
        raise HTTPException(status_code=404, detail="Listing not found")

    return templates.TemplateResponse(
        request=request,
        name="landlord-edit-listing.html",
        context={"user": user, "listing": listing},
    )


@router.post("/landlord/listings/{listing_id}/edit")
async def landlord_listing_update(
    request: Request,
    listing_id: int,
    user: AuthDep,
    title: str = Form(),
    area: str = Form(),
    price: int = Form(),
    amenities: str = Form(default=""),
    contact_phone: str = Form(),
    contact_email: str = Form(),
    photos: str = Form(default=""),
):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    result = listings.update_listing(
        user.id,
        listing_id,
        title=title,
        area=area,
        price=price,
        amenities=amenities,
        contact_phone=contact_phone,
        contact_email=contact_email,
        photos=photos,
    )
    if result.get("ok"):
        flash(request, "Listing updated successfully.", "success")
    else:
        flash(request, result.get("error", "Could not update listing"), "danger")
    return RedirectResponse(
        url=request.url_for("landlord_listings_view"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/landlord/listings")
async def landlord_listing_submit(
    request: Request,
    user: AuthDep,
    title: str = Form(),
    area: str = Form(),
    price: int = Form(),
    amenities: str = Form(),
    contact_phone: str = Form(),
    contact_email: str = Form(),
):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    result = listings.submit_listing(
        user.id,
        title=title,
        area=area,
        price=price,
        amenities=amenities,
        contact_phone=contact_phone,
        contact_email=contact_email,
    )
    if result.get("ok"):
        flash(request, "Listing submitted successfully.", "success")
    else:
        flash(request, result.get("error", "Could not submit listing"), "danger")
    return RedirectResponse(
        url=request.url_for("landlord_listings_view"),
        status_code=status.HTTP_303_SEE_OTHER,
    )


@router.post("/landlord/listings/{listing_id}/transition")
async def landlord_listing_transition(
    request: Request,
    listing_id: int,
    action: str = Form(),
    user: AuthDep = None,
):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    result = listings.transition(user.id, listing_id, action)
    if result.get("ok"):
        success_messages = {
            "activate": "Listing activated successfully.",
            "deactivate": "Listing deactivated successfully.",
            "resubmit": "Listing resubmitted successfully.",
        }
        flash(
            request,
            success_messages.get(action, "Listing updated successfully."),
            "success",
        )
    else:
        flash(request, result.get("error", "Could not update listing"), "danger")
    return RedirectResponse(
        url=request.url_for("landlord_listings_view"),
        status_code=status.HTTP_303_SEE_OTHER,
    )