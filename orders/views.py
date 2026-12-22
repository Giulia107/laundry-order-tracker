from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import services
from .forms import OrderForm
from .models import Client, Order, Status


def home(request):
    active = services.active_orders()
    return render(request, "orders/home.html", {
        "active_count": len(active),
        "overdue_count": sum(1 for o in active if o.is_overdue),
        "client_count": Client.objects.count(),
        "delivered_count": Order.objects.filter(status=Status.DELIVERED).count(),
    })


def order_list(request):
    return render(request, "orders/order_list.html", {"orders": services.active_orders()})


def order_new(request):
    form = OrderForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        order = form.save()
        order.events.create(status=order.status)
        messages.success(request, f"Order #{order.pk} for {order.client.name} added.")
        return redirect("order_list")
    return render(request, "orders/order_form.html", {"form": form})


@require_POST
def advance(request, order_id):
    order = get_object_or_404(Order, pk=order_id)
    if order.advance():
        messages.success(request, f"Order #{order.pk} ({order.client.name}) → {order.get_status_display()}.")
    return redirect("order_list")


@require_POST
def change_carts(request, order_id, action):
    order = get_object_or_404(Order, pk=order_id)
    if action == "add":
        order.carts += 1
    elif action == "remove":
        if order.carts <= 1:
            messages.error(request, "An order needs at least one cart.")
            return redirect("order_list")
        order.carts -= 1
    else:
        raise Http404("Unknown action")
    order.save(update_fields=["carts"])
    return redirect("order_list")


def delivered_list(request):
    orders = (Order.objects.filter(status=Status.DELIVERED)
              .select_related("client").order_by("-delivered_at")[:100])
    return render(request, "orders/delivered_list.html", {"orders": orders})


def dashboard(request):
    return render(request, "orders/dashboard.html", services.dashboard_stats())


def export_pdf(request):
    pdf = services.orders_pdf(services.active_orders())
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = 'inline; filename="active-orders.pdf"'
    return response
