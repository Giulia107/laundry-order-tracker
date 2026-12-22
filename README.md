# Laundry Order Tracker

A Django web app for a commercial laundry that serves hotels, care homes, gyms and restaurants. It tracks every order from pickup to delivery, measures how long each stage takes, flags late orders and prints the day's delivery sheet as a PDF.

> I first built a version of this app for a commercial laundry as a freelance project. This public version has been rewritten and cleaned up, and all data in it is fictional demo data.

![Dashboard](docs/screenshots/dashboard.png)

## Features

- **Order board.** Active orders sorted by delivery date, slot and time. One click moves an order to its next stage: received → washing → drying → ironing → packing → out for delivery → delivered.
- **Status log.** Every stage change is saved with a timestamp, so the app knows how long each order spent at each step.
- **Dashboard:**
  - **Where the time goes:** the average hours per stage, with the slowest stage flagged as the bottleneck. In the demo data that's ironing, at about 17 hours.
  - **On-time rate and average turnaround** over the last 30 days.
  - **Overdue orders** and **carts due over the next 7 days**, for planning staff.
  - **Biggest clients** by number of carts.
- **Printable delivery sheet.** A PDF of active orders, with late orders in red.
- **New order form** with validation: the delivery date can't be before the date the order was received.
- **Admin** for managing clients and orders, including each order's full status history.

## Screenshots

| Active orders | PDF delivery sheet |
|---|---|
| ![Active orders](docs/screenshots/orders.png) | ![PDF export](docs/screenshots/pdf_export.png) |
| **Home** | **New order** |
| ![Home](docs/screenshots/home.png) | ![New order](docs/screenshots/new_order.png) |

## How it works

- `orders/models.py`: the data model.
  - **`Client`**: a customer and its city.
  - **`Order`**: carts, pickup, delivery date, slot and optional time, and the current stage.
  - **`StatusEvent`**: one row per stage change.
  - **`Order.advance()`** moves an order to its next stage. The status change and its log entry are saved in a single database transaction.
- `orders/services.py`: the logic, kept separate from the views so it can be tested on its own.
  - **`active_orders()`** sorts the order board.
  - **`stage_durations()`** turns the status log into average hours per stage.
  - **`dashboard_stats()`** computes the on-time rate, turnaround, workload and top clients.
  - **`orders_pdf()`** builds the delivery sheet with ReportLab.
- `orders/management/commands/seed_demo.py` generates about five weeks of realistic, fictional orders and their full status history.

## Tech stack

Python · Django · SQLite (local) / PostgreSQL (production) · ReportLab · HTML/CSS

## Run it locally

```bash
git clone https://github.com/Giulia107/laundry-order-tracker.git
cd laundry-order-tracker
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo          # fictional demo data
python manage.py createsuperuser    # optional, for /admin
python manage.py runserver
```

Then open http://127.0.0.1:8000.

## Tests

```bash
python manage.py test
```

There are 10 tests. They cover:

- the stage flow and its log
- carts never dropping below one
- 404s for unknown orders
- a regression test for a sorting bug from the original version (orders with and without a delivery time on the same day)
- form validation
- the dashboard figures, checked against a hand-calculated example
- the PDF export

## Configuration

Settings are read from environment variables, so no secrets are stored in the code. Copy `.env.example` to `.env` to set them locally:

| Variable | Purpose | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | Secret key, required in production | development-only key |
| `DJANGO_DEBUG` | `True` / `False` | `True` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host names | `localhost,127.0.0.1` |
| `DATABASE_URL` | e.g. `postgres://user:pass@host/db` | local SQLite |

## Possible next steps

- Log-in accounts for staff, with roles for drivers and the ironing room
- An estimate of each order's delivery time from the stage averages
- Charts of the weekly trend in on-time rate and turnaround
