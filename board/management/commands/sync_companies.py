"""Put the carrier list into its intended shape.

Safe to re-run. Merges casing duplicates left over from earlier seeds, drops
names the shop never used, and fixes the display order.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from board.models import Card, Company

# Order staff actually think in, not alphabetical.
CANONICAL = [
    "Munisa",
    "UMT",
    "OSC",
    "Fairway",
    "Slate",
    "UM Cargo",
    "Shon",
    "X Road",
    "UGG",
]

# Names that were only ever test data.
DROP = ["Cadence", "XTRA"]


class Command(BaseCommand):
    help = "Normalise the company list: merge duplicates, drop unused, fix order."

    @transaction.atomic
    def handle(self, *args, **options):
        for index, name in enumerate(CANONICAL, start=1):
            matches = list(Company.objects.filter(name__iexact=name).order_by("id"))
            if matches:
                keep = matches[0]
                # Point every card at the survivor before deleting the rest,
                # so no card silently loses its carrier.
                for extra in matches[1:]:
                    Card.objects.filter(company=extra).update(company=keep)
                    extra.delete()
                    self.stdout.write(f"Merged duplicate: {extra.name} -> {keep.name}")
                keep.name = name
                keep.position = index
                keep.is_builtin = True
                keep.is_active = True
                keep.save()
            else:
                Company.objects.create(name=name, position=index, is_builtin=True)
                self.stdout.write(f"Added: {name}")

        for name in DROP:
            for row in Company.objects.filter(name__iexact=name):
                moved = Card.objects.filter(company=row).update(company=None)
                row.delete()
                self.stdout.write(f"Removed {name} ({moved} card(s) left with no company)")

        # Anything staff added themselves sorts after the regulars.
        tail = Company.objects.exclude(is_builtin=True).order_by("name")
        for offset, row in enumerate(tail, start=1):
            row.position = len(CANONICAL) + offset
            row.save(update_fields=["position"])

        names = list(Company.objects.values_list("name", flat=True))
        self.stdout.write(self.style.SUCCESS("Order: " + " · ".join(names)))