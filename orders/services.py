"""Business logic and analytics, kept out of the views so they can be tested directly."""

from collections import Counter, defaultdict
from datetime import timedelta
from io import BytesIO

from django.db.models import Sum
from django.utils import timezone

from .models import STATUS_FLOW, Order, Status


def active_orders():
    orders = Order.objects.exclude(status=Status.DELIVERED).select_related("client")
    return sorted(orders, key=Order.sort_key)


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def stage_durations(orders):
    """Average hours an order spends in each stage, from the status log."""
    hours = defaultdict(list)
    for order in orders:
        events = list(order.events.all())
        for current, nxt in zip(events, events[1:]):
            hours[current.status].append((nxt.at - current.at).total_seconds() / 3600)
    labels = dict(Status.choices)
    rows = [
        {"status": labels[s], "hours": _mean(hours[s]), "count": len(hours[s])}
        for s in STATUS_FLOW[:-1]
        if hours[s]
    ]
    longest = max((r["hours"] for r in rows), default=None)
    for r in rows:
        r["share"] = r["hours"] / longest * 100 if longest else 0
        r["bottleneck"] = r["hours"] == longest
    return rows


def dashboard_stats(today=None, window_days=30):
    today = today or timezone.localdate()
    since = today - timedelta(days=window_days)
    active = active_orders()

    delivered = list(
        Order.objects.filter(status=Status.DELIVERED, delivered_at__date__gte=since)
        .select_related("client")
        .prefetch_related("events")
    )
    turnaround = [(timezone.localtime(o.delivered_at).date() - o.received_on).days for o in delivered]
    on_time = [timezone.localtime(o.delivered_at).date() <= o.due_date for o in delivered]

    labels = dict(Status.choices)
    by_status = Counter(o.status for o in active)

    top_clients = (
        Order.objects.filter(received_on__gte=since)
        .values("client__name")
        .annotate(carts=Sum("carts"))
        .order_by("-carts")[:5]
    )

    next_week = [today + timedelta(days=i) for i in range(7)]
    load = {d: 0 for d in next_week}
    for o in active:
        if o.due_date in load:
            load[o.due_date] += o.carts
    peak = max(load.values()) or 1

    return {
        "today": today,
        "window_days": window_days,
        "active_count": len(active),
        "active_carts": sum(o.carts for o in active),
        "by_status": [{"status": labels[s], "count": by_status.get(s, 0)} for s in STATUS_FLOW[:-1]],
        "overdue": [o for o in active if o.due_date < today],
        "due_today": [o for o in active if o.due_date == today],
        "delivered_count": len(delivered),
        "avg_turnaround_days": _mean(turnaround),
        "on_time_rate": _mean(1 if x else 0 for x in on_time) * 100 if on_time else None,
        "stages": stage_durations(delivered),
        "top_clients": list(top_clients),
        "load": [{"date": d, "carts": c, "share": c / peak * 100} for d, c in load.items()],
    }


def orders_pdf(orders, title="Active orders"):
    """Printable delivery sheet for the drivers and the ironing room."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title=title)
    styles = getSampleStyleSheet()
    now = timezone.localtime()
    elements = [
        Paragraph(title, styles["Title"]),
        Paragraph(f"Generated {now:%A %d %B %Y, %H:%M} · {len(orders)} orders · "
                  f"{sum(o.carts for o in orders)} carts", styles["Normal"]),
        Spacer(1, 8 * mm),
    ]
    data = [["#", "Client", "City", "Carts", "Received", "Delivery", "Slot", "Time", "Status"]]
    for o in orders:
        data.append([
            str(o.pk), o.client.name, o.client.city, str(o.carts), f"{o.received_on:%d %b}",
            f"{o.due_date:%a %d %b}", o.get_due_slot_display(),
            o.due_time.strftime("%H:%M") if o.due_time else "–",
            o.get_status_display() + ("  (late)" if o.is_overdue else ""),
        ])
    table = Table(data, repeatRows=1, colWidths=[12 * mm, 62 * mm, 35 * mm, 16 * mm, 24 * mm, 30 * mm, 24 * mm, 16 * mm, 40 * mm])
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    for i, o in enumerate(orders, start=1):
        if o.is_overdue:
            style.append(("TEXTCOLOR", (8, i), (8, i), colors.HexColor("#b91c1c")))
    table.setStyle(TableStyle(style))
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()
