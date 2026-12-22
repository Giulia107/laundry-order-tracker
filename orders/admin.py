from django.contrib import admin

from .models import Client, Order, StatusEvent


@admin.register(Client)
class ClientAdmin(admin.ModelAdmin):
    list_display = ["name", "city"]
    search_fields = ["name", "city"]


class StatusEventInline(admin.TabularInline):
    model = StatusEvent
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ["id", "client", "carts", "received_on", "due_date", "due_slot", "due_time", "status"]
    list_filter = ["status", "due_slot", "due_date"]
    search_fields = ["client__name", "client__city"]
    autocomplete_fields = ["client"]
    inlines = [StatusEventInline]
