from django import forms

from .models import Order


class OrderForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ["client", "carts", "received_on", "pickup_slot", "due_date", "due_slot", "due_time"]
        widgets = {
            "received_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "due_time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        }
        labels = {"due_date": "Delivery date", "due_slot": "Delivery slot", "due_time": "Delivery time"}
