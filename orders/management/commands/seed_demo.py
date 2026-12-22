"""Load fictional demo data: 6 clients and about five weeks of orders with a full status history."""

import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from orders.models import STATUS_FLOW, Client, Order, Slot, Status, StatusEvent

CLIENTS = [
    ("Harbour View Hotel", "Portsmouth"),
    ("The Old Mill B&B", "Bath"),
    ("Riverside Bistro", "Oxford"),
    ("Greenfield Care Home", "Reading"),
    ("Kingsway Fitness Club", "London"),
    ("Seafront Spa", "Brighton"),
]
WEIGHTS = [5, 2, 2, 4, 3, 2]

# Typical hours spent in each stage (min, max). Ironing is deliberately the slow one.
STAGE_HOURS = {
    Status.RECEIVED: (1, 4),
    Status.WASHING: (2, 4),
    Status.DRYING: (1.5, 3),
    Status.IRONING: (8, 26),
    Status.PACKING: (0.5, 1.5),
    Status.OUT_FOR_DELIVERY: (1, 4),
}
SLOT_START = {Slot.MORNING: 8, Slot.AFTERNOON: 13, Slot.EVENING: 17}


class Command(BaseCommand):
    help = "Load fictional demo data (use --reset to delete existing orders and clients first)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")
        parser.add_argument("--days", type=int, default=35)
        parser.add_argument("--seed", type=int, default=7)

    @transaction.atomic
    def handle(self, *args, reset=False, days=35, seed=7, **options):
        if reset:
            Order.objects.all().delete()
            Client.objects.all().delete()
        rng = random.Random(seed)
        clients = [Client.objects.get_or_create(name=n, city=c)[0] for n, c in CLIENTS]
        now = timezone.now()
        today = timezone.localdate()
        tz = timezone.get_current_timezone()
        created = 0

        for back in range(days, -1, -1):
            day = today - timedelta(days=back)
            if day.weekday() == 6:  # closed on Sundays
                continue
            for _ in range(rng.choice([1, 1, 2, 2, 3])):
                client = rng.choices(clients, weights=WEIGHTS)[0]
                pickup = rng.choice(list(Slot))
                start = datetime.combine(day, time(SLOT_START[pickup], rng.randint(0, 59)), tzinfo=tz)
                if start > now:
                    continue
                due = day + timedelta(days=rng.choice([1, 2, 2, 3]))
                if due.weekday() == 6:
                    due += timedelta(days=1)
                due_slot = rng.choice(list(Slot))
                stalled = back in (4, 5) and rng.random() < 0.6  # a couple of late orders stuck in ironing

                self._create(rng, client, day, pickup, start, due, due_slot, now, stalled)
                created += 1

        # Orders picked up in the last day and a half, so the board shows every stage.
        for _ in range(9):
            start = now - timedelta(hours=rng.uniform(0.5, 34))
            day = timezone.localtime(start).date()
            pickup = Slot.MORNING if timezone.localtime(start).hour < 12 else Slot.AFTERNOON
            due = today + timedelta(days=rng.choice([0, 1, 1, 2, 3, 4]))
            if due.weekday() == 6:
                due += timedelta(days=1)
            self._create(rng, rng.choices(clients, weights=WEIGHTS)[0], day, pickup, start, due,
                         rng.choice(list(Slot)), now)
            created += 1

        if options.get("verbosity", 1):
            self.stdout.write(self.style.SUCCESS(f"Created {created} demo orders for {len(clients)} clients."))

    def _create(self, rng, client, day, pickup, start, due, due_slot, now, stalled=False):
        order = Order.objects.create(
            client=client, carts=rng.choices([1, 2, 3, 4, 5], [3, 4, 3, 2, 1])[0],
            received_on=day, pickup_slot=pickup, due_date=due, due_slot=due_slot,
            due_time=time(SLOT_START[due_slot] + rng.randint(0, 3), rng.choice([0, 30])) if rng.random() < 0.4 else None,
        )
        at, status = start, Status.RECEIVED
        events = [StatusEvent(order=order, status=status, at=at)]
        for nxt in STATUS_FLOW[1:]:
            if stalled and status == Status.IRONING:
                break
            low, high = STAGE_HOURS[status]
            hours = rng.uniform(low, high) * (1.8 if rng.random() < 0.1 else 1)
            at = at + timedelta(hours=hours)
            if at > now:
                break
            status = Status(nxt)
            events.append(StatusEvent(order=order, status=status, at=at))
        StatusEvent.objects.bulk_create(events)
        order.status = status
        order.delivered_at = at if status == Status.DELIVERED else None
        order.save(update_fields=["status", "delivered_at"])
        return order
