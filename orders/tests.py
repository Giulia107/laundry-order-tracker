from datetime import date, datetime, time, timedelta

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import services
from .forms import OrderForm
from .models import Client, Order, Status, StatusEvent


def make_order(client, **kw):
    today = timezone.localdate()
    defaults = dict(received_on=today, due_date=today + timedelta(days=2))
    defaults.update(kw)
    return Order.objects.create(client=client, **defaults)


class OrderFlowTests(TestCase):
    def setUp(self):
        self.client_obj = Client.objects.create(name="Test Hotel", city="Leeds")

    def test_advance_moves_one_stage_and_logs_it(self):
        o = make_order(self.client_obj)
        self.client.post(reverse("advance", args=[o.pk]))
        o.refresh_from_db()
        self.assertEqual(o.status, Status.WASHING)
        self.assertEqual(o.events.last().status, Status.WASHING)

    def test_delivery_sets_timestamp_and_stops(self):
        o = make_order(self.client_obj, status=Status.OUT_FOR_DELIVERY)
        self.assertTrue(o.advance())
        self.assertIsNotNone(o.delivered_at)
        self.assertFalse(o.advance())  # nothing after delivered
        self.assertEqual(o.events.count(), 1)

    def test_advance_requires_post(self):
        o = make_order(self.client_obj)
        self.assertEqual(self.client.get(reverse("advance", args=[o.pk])).status_code, 405)
        o.refresh_from_db()
        self.assertEqual(o.status, Status.RECEIVED)

    def test_carts_never_below_one(self):
        o = make_order(self.client_obj, carts=1)
        self.client.post(reverse("change_carts", args=[o.pk, "remove"]))
        o.refresh_from_db()
        self.assertEqual(o.carts, 1)
        self.client.post(reverse("change_carts", args=[o.pk, "add"]))
        o.refresh_from_db()
        self.assertEqual(o.carts, 2)

    def test_unknown_order_or_action_is_404(self):
        o = make_order(self.client_obj)
        self.assertEqual(self.client.post(reverse("advance", args=[999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("change_carts", args=[o.pk, "double"])).status_code, 404)

    def test_sorting_with_and_without_time_does_not_crash(self):
        # Regression: the original version compared dates with times and crashed here.
        day = timezone.localdate() + timedelta(days=1)
        a = make_order(self.client_obj, due_date=day, due_slot="morning", due_time=None)
        b = make_order(self.client_obj, due_date=day, due_slot="morning", due_time=time(9, 0))
        c = make_order(self.client_obj, due_date=day, due_slot="afternoon", due_time=time(13, 0))
        self.assertEqual([o.pk for o in services.active_orders()], [b.pk, a.pk, c.pk])
        self.assertEqual(self.client.get(reverse("order_list")).status_code, 200)

    def test_form_rejects_delivery_before_received(self):
        today = timezone.localdate()
        form = OrderForm(data={"client": self.client_obj.pk, "carts": 1, "received_on": today,
                               "pickup_slot": "morning", "due_date": today - timedelta(days=1),
                               "due_slot": "morning"})
        self.assertFalse(form.is_valid())
        self.assertIn("due_date", form.errors)

    def test_new_order_view_creates_order_and_first_event(self):
        today = timezone.localdate()
        r = self.client.post(reverse("order_new"), {"client": self.client_obj.pk, "carts": 2, "received_on": today,
                                                    "pickup_slot": "morning", "due_date": today + timedelta(days=1),
                                                    "due_slot": "evening"})
        self.assertRedirects(r, reverse("order_list"))
        o = Order.objects.get()
        self.assertEqual(o.events.get().status, Status.RECEIVED)


class AnalyticsTests(TestCase):
    def test_stage_durations_turnaround_and_on_time_rate(self):
        c = Client.objects.create(name="Spa", city="Bath")
        today = date(2026, 3, 10)
        tz = timezone.get_current_timezone()
        start = datetime(2026, 3, 8, 8, 0, tzinfo=tz)
        # Order 1: delivered on its due date. Order 2: due on 8 March, delivered on 9 March (late).
        for due in (date(2026, 3, 9), date(2026, 3, 8)):
            o = Order.objects.create(client=c, received_on=start.date(), due_date=due,
                                     status=Status.DELIVERED, delivered_at=start + timedelta(hours=26))
            hours = [0, 2, 5, 7, 22, 23, 26]  # received, washing, drying, ironing, packing, out, delivered
            for status, h in zip([s.value for s in Status], hours):
                StatusEvent.objects.create(order=o, status=status, at=start + timedelta(hours=h))
        stats = services.dashboard_stats(today=today)
        self.assertEqual(stats["delivered_count"], 2)
        self.assertEqual(stats["on_time_rate"], 50)
        self.assertEqual(stats["avg_turnaround_days"], 1)
        stages = {s["status"]: s for s in stats["stages"]}
        self.assertEqual(stages["Ironing"]["hours"], 15)
        self.assertTrue(stages["Ironing"]["bottleneck"])
        self.assertEqual(stages["Washing"]["hours"], 3)


class PagesTests(TestCase):
    def test_all_pages_and_pdf_with_demo_data(self):
        call_command("seed_demo", verbosity=0)
        self.assertGreater(Order.objects.count(), 30)
        for name in ["home", "dashboard", "order_list", "order_new", "delivered_list"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        r = self.client.get(reverse("export_pdf"))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
