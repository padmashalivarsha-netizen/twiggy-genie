
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)

from backend.database import SessionLocal
from backend.models import Restaurant, Dish


router = APIRouter(
    prefix="/api/menu",
    tags=["Menu"]
)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/{restaurant_id}")
def get_menu(
    restaurant_id: str,
    db: Session = Depends(get_db)
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).order_by(Dish.rating.desc()).all()

    return {
        "restaurant_id": restaurant.id,
        "restaurant_name": restaurant.name,
        "total_dishes": len(dishes),
        "menu": [
            {
                "id": dish.id,
                "name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "price": dish.price,
                "prep_minutes": dish.prep_minutes,
                "rating": dish.rating
            }
            for dish in dishes
        ]
    }


@router.get("/{restaurant_id}/pdf")
def download_menu_pdf(
    restaurant_id: str,
    db: Session = Depends(get_db)
):
    restaurant = db.query(Restaurant).filter(
        Restaurant.id == restaurant_id
    ).first()

    if not restaurant:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    dishes = db.query(Dish).filter(
        Dish.restaurant_id == restaurant_id
    ).order_by(Dish.veg_type, Dish.name).all()

    if not dishes:
        raise HTTPException(
            status_code=404,
            detail="No menu items available"
        )

    buffer = BytesIO()

    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "MenuTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#254B32"),
        fontSize=20
    )

    subtitle_style = ParagraphStyle(
        "MenuSubtitle",
        parent=styles["Normal"],
        alignment=TA_CENTER,
        fontSize=10
    )

    story = [
        Paragraph("TWIGGY GENIE", title_style),
        Paragraph(
            f"Restaurant Menu - {restaurant.name}",
            subtitle_style
        ),
        Spacer(1, 8 * mm),
        Paragraph(
            f"Total dishes: {len(dishes)}",
            styles["Normal"]
        ),
        Spacer(1, 4 * mm)
    ]

    table_data = [[
        "Dish",
        "Type",
        "Price (Rs.)",
        "Rating",
        "Jain",
        "Spice",
        "Allergens",
        "Prep (min)"
    ]]

    for dish in dishes:
        table_data.append([
            str(dish.name or ""),
            str(dish.veg_type or "Unknown"),
            str(dish.price if dish.price is not None else "-"),
            str(dish.rating if dish.rating is not None else "-"),
            "Yes" if dish.jain_friendly else "No",
            str(dish.spice_level or "-"),
            str(dish.allergens or "Not specified"),
            str(dish.prep_minutes or "-")
        ])

    menu_table = Table(
        table_data,
        repeatRows=1,
        colWidths=[
            48 * mm,
            23 * mm,
            22 * mm,
            17 * mm,
            15 * mm,
            20 * mm,
            48 * mm,
            20 * mm
        ]
    )

    menu_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0),
         colors.HexColor("#254B32")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#F2F7EF")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(menu_table)

    document.build(story)

    buffer.seek(0)

    filename = f"menu_{restaurant.id}.pdf"

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            )
        }
    )
