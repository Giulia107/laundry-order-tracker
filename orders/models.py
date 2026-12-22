from datetime import time

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils import timezone


class Client(models.Model):
    name = models.CharField(max_length=100)
    city = models.CharField(max_length=100)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.city})"


class Slot(models.TextChoices):
    MORNING = "morning", "Morning"
    AFTERNOON = "afternoon", "Afternoon"
    EVENING = "evening", "Evening"


SLOT_RANK = {Slot.MORNING: 0, Slot.AFTERNOON: 1, Slot.EVENING: 2}


class Status(models.TextChoices):
    RECEIVED = "received", "Received"
    WASHING = "washing", "Washing"
    DRYING = "drying", "Drying"
    IRONING = "ironing", "Ironing"
    PACKING = "packing", "Packing"
    OUT_FOR_DELIVERY = "out", "Out for delivery"
    DELIVERED = "delivered", "Delivered"


STATUS_FLOW = [s.value for s in Status]


class Order(models.Model):
    client = models.ForeignKey(Client, on_delete=models.PROTECT, related_name="orders")
    carts = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    received_on = models.DateField(default=timezone.localdate)
    pickup_slot = models.CharField(max_length=10, choices=Slot.choices, default=Slot.MORNING)
    due_date = models.DateField()
    due_slot = models.CharField(max_length=10, choices=Slot.choices, default=Slot.MORNING)
    due_time = models.TimeField(null=True, blank=True, help_text="Optional exact time.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RECEIVED)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"#{self.pk} {self.client.name} – due {self.due_date:%a %d %b}"

    def clean(self):
        if self.due_date and self.received_on and self.due_date < self.received_on:
            raise ValidationError({"due_date": "The delivery date cannot be before the date received."})

    # Sorting: date, then slot, then exact time (orders without a time go last in their slot).
    # The original version mixed dates and times in one key, which crashed the page.
    def sort_key(self):
        return (self.due_date, SLOT_RANK.get(self.due_slot, 9), self.due_time or time.max, self.pk or 0)

    @property
    def is_delivered(self):
        return self.status == Status.DELIVERED

    @property
    def is_overdue(self):
        return not self.is_delivered and self.due_date < timezone.localdate()

    @property
    def step_number(self):
        return STATUS_FLOW.index(self.status) + 1

    @property
    def next_status(self):
        i = STATUS_FLOW.index(self.status)
        return Status(STATUS_FLOW[i + 1]) if i + 1 < len(STATUS_FLOW) else None

    def advance(self, at=None):
        """Move the order to the next stage and log the change. Returns False if already delivered."""
        nxt = self.next_status
        if nxt is None:
            return False
        at = at or timezone.now()
        with transaction.atomic():
            self.status = nxt
            if nxt == Status.DELIVERED:
                self.delivered_at = at
            self.save(update_fields=["status", "delivered_at"])
            StatusEvent.objects.create(order=self, status=nxt, at=at)
        return True


class StatusEvent(models.Model):
    """When each order entered each stage: used to measure where time is spent."""

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=10, choices=Status.choices)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["at", "pk"]

    def __str__(self):
        return f"{self.order_id} → {self.get_status_display()} at {self.at:%d %b %H:%M}"
