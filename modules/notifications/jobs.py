from datetime import date, datetime, timedelta

from django.db.models import Max, Min, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from modules.ledger import services as ledger
from modules.ledger.choices import EntryKind
from modules.notifications import fcm
from modules.notifications.choices import NotificationKind as Kind
from modules.notifications.models import Notification
from modules.shops.choices import PartyKind
from modules.shops.models import Shop

# Params are ready-to-show strings. No customer or staff names: push text passes through Google
# and shows on lock screens.
Found = tuple[dict[str, str], str] | None


def low_stock(shop: Shop, today: date) -> Found:
    products = ledger.low_stock_products(shop)
    if not products:
        return None
    return {"count": str(len(products)), "items": ", ".join(p.name for p in products[:3])}, "/stock"


def attendance(shop: Shop, today: date) -> Found:
    # Absent is no entry, so only a day with no attendance at all is "not marked".
    staff = shop.parties.filter(kind=PartyKind.STAFF, is_active=True).count()
    marked = ledger.live_entries().filter(shop=shop, kind=EntryKind.ATTENDANCE, occurred_on=today).exists()
    return None if not staff or marked else ({"count": str(staff)}, "/staff")


def day_summary(shop: Shop, today: date) -> Found:
    sums = ledger.totals(shop, (EntryKind.CREDIT_GIVEN, EntryKind.PAYMENT_RECEIVED), today, today)
    moved = len(ledger.stock_moves(shop, today, today))
    if not moved and not any(sums.values()):
        return None
    params = {
        "credit": ledger.format_inr(sums[EntryKind.CREDIT_GIVEN]),
        "payment": ledger.format_inr(sums[EntryKind.PAYMENT_RECEIVED]),
        "items": str(moved),
    }
    return params, "/entries"


def salary_due(shop: Shop, today: date) -> Found:
    last_month = today.replace(day=1) - timedelta(days=1)
    staff = shop.parties.filter(kind=PartyKind.STAFF, is_active=True, monthly_salary__gt=0)
    owed = [(p, ledger.staff_due(p, last_month).due) for p in staff]
    owed = [(p, due) for p, due in owed if due > 0]
    if not owed:
        return None
    target = f"/staff/{owed[0][0].pk}" if len(owed) == 1 else "/staff"
    return {"count": str(len(owed)), "total": ledger.format_inr(sum(due for _, due in owed))}, target


def collect_payments(shop: Shop, today: date) -> Found:
    "Customers who owe and have paid nothing for 30 days (counted from their first credit if they never paid)."
    live = Q(entries__reversal__isnull=True)
    customers = ledger.with_balance(shop.parties.filter(kind=PartyKind.CUSTOMER)).annotate(
        since=Coalesce(
            Max("entries__occurred_on", filter=live & Q(entries__kind=EntryKind.PAYMENT_RECEIVED)),
            Min("entries__occurred_on", filter=live & Q(entries__kind=EntryKind.CREDIT_GIVEN)),
        )
    )
    late = list(customers.filter(balance__gt=0, since__lte=today - timedelta(days=30)).order_by("-balance"))
    if not late:
        return None
    target = f"/customer/{late[0].pk}" if len(late) == 1 else "/khata"
    return {"count": str(len(late)), "total": ledger.format_inr(sum(c.balance for c in late))}, target


# (kind, first IST hour, which days, job). The cron calls at 09, 10, 11 and 21 IST; a job stays due for
# three hours, so a run lost to a cold start is caught by the next one.
JOBS = (
    (Kind.LOW_STOCK, 9, lambda d: True, low_stock),
    (Kind.SALARY_DUE, 10, lambda d: d.day == 1, salary_due),
    (Kind.COLLECT_PAYMENTS, 10, lambda d: d.weekday() == 0, collect_payments),
    (Kind.ATTENDANCE, 11, lambda d: True, attendance),
    (Kind.DAY_SUMMARY, 21, lambda d: True, day_summary),
)


def run(now: datetime | None = None) -> int:
    "Create and push every notification due now; returns how many were created."
    now = timezone.localtime(now)
    today, created = now.date(), 0
    due = [job for job in JOBS if job[1] <= now.hour < job[1] + 3 and job[2](today)]
    # ponytail: every shop in one request; batch or queue when shops grow past a few hundred.
    for shop in Shop.objects.all() if due else ():
        for kind, _, _, job in due:
            key = f"{kind}:{today}"
            if Notification.objects.filter(shop=shop, key=key).exists() or not (found := job(shop, today)):
                continue
            params, target = found
            notification, new = Notification.objects.get_or_create(
                shop=shop, key=key, defaults={"kind": kind, "params": params, "target": target}
            )
            if new:
                created += 1
                fcm.send(notification)
    return created
