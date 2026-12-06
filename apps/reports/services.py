import csv, io
from decimal import Decimal
from html import escape
from django.db.models import Sum
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from apps.orders.models import Order
from apps.payments.models import Payment, Refund


def receipt_pdf(order):
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=(595, 842),
        rightMargin=45,
        leftMargin=45,
        topMargin=45,
        bottomMargin=45,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("FEAST REPUBLIC", styles["Title"]),
        Paragraph("Verified payment receipt", styles["Heading2"]),
        Paragraph(escape(order.number), styles["Normal"]),
        Paragraph(
            timezone.localtime(order.created_at).strftime("%d %B %Y"), styles["Normal"]
        ),
        Spacer(1, 20),
    ]
    rows = [["Meal", "Qty", "Unit (NGN)", "Total (NGN)"]]
    for item in order.items.all():
        text = escape(item.name) + (
            f'<br/><font size="8">{escape(item.options_label)}</font>'
            if item.options_label
            else ""
        )
        rows.append(
            [
                Paragraph(text, styles["Normal"]),
                str(item.quantity),
                f"{item.price:,.2f}",
                f"{item.price * item.quantity:,.2f}",
            ]
        )
    table = Table(rows, colWidths=[260, 40, 90, 95], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#b83823")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d9d9d9")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story += [table, Spacer(1, 20)]
    for title, value in [
        ("Subtotal", order.subtotal),
        ("Discount", -order.discount),
        ("Delivery", order.delivery_fee),
        ("Total paid", order.total),
    ]:
        story.append(
            Paragraph(
                f"{title}: NGN {value:,.2f}",
                styles["Heading3"] if title == "Total paid" else styles["Normal"],
            )
        )
    story.extend(
        [Spacer(1, 20), Paragraph("Thank you for gathering with us.", styles["Normal"])]
    )
    document.build(story)
    buffer.seek(0)
    return buffer


def filtered_orders(params):
    from rest_framework.exceptions import ValidationError
    from datetime import date

    orders = Order.objects.prefetch_related("items").all()
    for key, lookup in [
        ("from", "created_at__date__gte"),
        ("to", "created_at__date__lte"),
    ]:
        value = params.get(key)
        if value:
            try:
                date.fromisoformat(value)
            except ValueError:
                raise ValidationError("Use ISO dates: YYYY-MM-DD.")
            orders = orders.filter(**{lookup: value})
    return orders


def analytics(orders):
    ids = orders.values_list("pk", flat=True)
    paid = Payment.objects.filter(order_id__in=ids, status="PAID")
    refunded = Refund.objects.filter(payment__order_id__in=ids, status="REFUNDED")
    gross = paid.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    refunds = refunded.aggregate(total=Sum("amount"))["total"] or Decimal("0")
    return {
        "grossRevenue": gross,
        "refundedValue": refunds,
        "netRevenue": gross - refunds,
        "totalOrders": orders.count(),
        "pendingOrders": orders.filter(status="PENDING").count(),
        "activeOrders": orders.filter(
            status__in=["CONFIRMED", "PREPARING", "READY", "OUT_FOR_DELIVERY"]
        ).count(),
        "completedOrders": orders.filter(status="DELIVERED").count(),
        "cancelledOrders": orders.filter(status__in=["CANCELLED", "REJECTED"]).count(),
        "averageOrderValue": gross / paid.count() if paid.exists() else 0,
        "discounts": orders.filter(
            payment_status__in=["PAID", "REFUND_PENDING", "REFUNDED"]
        ).aggregate(total=Sum("discount"))["total"]
        or 0,
    }


def safe_cell(value):
    value = str(value)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def csv_report(orders, kind):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if kind == "meals":
        from apps.orders.models import OrderItem

        rows = (
            OrderItem.objects.filter(order__in=orders, order__payment_status="PAID")
            .values("name")
            .annotate(quantity=Sum("quantity"))
        )
        writer.writerow(["Meal", "Quantity"])
        for row in rows:
            writer.writerow([safe_cell(row["name"]), row["quantity"]])
    else:
        if kind == "refunds":
            orders = orders.filter(payment_status__in=["REFUNDED", "REFUND_PENDING"])
        if kind == "discounts":
            orders = orders.filter(discount__gt=0)
        writer.writerow(
            [
                "Order",
                "Created",
                "Total NGN",
                "Discount NGN",
                "Payment status",
                "Order status",
            ]
        )
        for order in orders:
            writer.writerow(
                [
                    order.number,
                    order.created_at.isoformat(),
                    order.total,
                    order.discount,
                    order.payment_status,
                    order.status,
                ]
            )
    return buffer.getvalue()
