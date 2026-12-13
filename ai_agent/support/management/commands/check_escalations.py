"""Re-alert critical escalations nobody has acknowledged within ESCALATION_SLA_MINUTES.

Run every minute from cron or a scheduler:
    python manage.py check_escalations
or keep it running next to the web server:
    python manage.py check_escalations --watch
"""

import time
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from realtime import notify
from support.models import Escalation


def overdue_escalations():
    cutoff = timezone.now() - timedelta(minutes=settings.ESCALATION_SLA_MINUTES)
    return Escalation.objects.filter(
        severity=Escalation.Severity.CRITICAL, status=Escalation.Status.OPEN,
        created_at__lte=cutoff, sla_alerted_at__isnull=True,
    ).select_related("shop", "conversation__user", "conversation__order")


def realert_overdue() -> int:
    count = 0
    for escalation in overdue_escalations():
        escalation.sla_alerted_at = timezone.now()
        escalation.save(update_fields=["sla_alerted_at", "updated_at"])
        notify.escalation_event(escalation, "escalation.sla", platform=True)  # shop staff and platform admins
        count += 1
    return count


class Command(BaseCommand):
    help = "Re-alert unacknowledged critical escalations to the shop and platform admins."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Keep checking every 30 seconds.")

    def handle(self, *args, watch=False, **options):
        while True:
            count = realert_overdue()
            if count or not watch:
                self.stdout.write(f"Re-alerted {count} overdue critical escalation(s).")
            if not watch:
                return
            time.sleep(30)
