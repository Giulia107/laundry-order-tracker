from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("orders/", views.order_list, name="order_list"),
    path("orders/new/", views.order_new, name="order_new"),
    path("orders/delivered/", views.delivered_list, name="delivered_list"),
    path("orders/export.pdf", views.export_pdf, name="export_pdf"),
    path("orders/<int:order_id>/advance/", views.advance, name="advance"),
    path("orders/<int:order_id>/carts/<str:action>/", views.change_carts, name="change_carts"),
]
