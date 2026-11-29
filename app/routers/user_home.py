from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import status
from app.dependencies.session import SessionDep
from app.dependencies.auth import AuthDep, IsUserLoggedIn, get_current_user, is_admin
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


@router.get("/landlord/listings", response_class=HTMLResponse)
async def landlord_listings_view(request: Request, user: AuthDep):
    if user.role != "landlord":
        raise HTTPException(status_code=403, detail="Landlord access required")

    all_listings = listings.list_all()
    landlord_listings = [
        listing for listing in all_listings
        if listing["landlord_id"] == user.id
    ]
    return templates.TemplateResponse(
        request=request,
        name="landlord-listings.html",
        context={
            "user": user,
            "listings": landlord_listings,
        },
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