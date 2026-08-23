"""Prepare a fresh database: the five default columns and the carrier list.

Safe to re-run. Columns are matched on `kind`, not title, so renaming a
column on the board can never make this command create a duplicate.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from board.models import BoardList, Company

# (kind, default title). Only one column per kind is created here; extra
# columns are made from the board itself.
LISTS = [
    (BoardList.KIND_ACTIVE, "In Yard"),
    (BoardList.KIND_ACTIVE, "In Progress"),
    (BoardList.KIND_READY_TRUCKS, "Ready Trucks"),
    (BoardList.KIND_READY_TRAILERS, "Ready Trailers"),
    (BoardList.KIND_ON_HOLD, "On Hold / Outside Shop"),
]

CARRIERS = ["Munisa", "UMT", "OSC", "Fairway", "Slate", "UM Cargo", "Shon", "X Road", "UGG"]


class Command(BaseCommand):
    help = "Create the default columns and carriers if they are missing."

    @transaction.atomic
    def handle(self, *args, **options):
        seen = {}
        for position, (kind, title) in enumerate(LISTS, start=1):
            rank = seen.get(kind, 0)
            seen[kind] = rank + 1
            existing = list(BoardList.objects.filter(kind=kind).order_by("position", "id"))
            if rank < len(existing):
                continue
            BoardList.objects.create(title=title, kind=kind, position=position)
            self.stdout.write(f"Column: {title}")

        for position, name in enumerate(CARRIERS, start=1):
            row = Company.objects.filter(name__iexact=name).first()
            if row:
                row.name, row.position, row.is_builtin = name, position, True
                row.save()
            else:
                Company.objects.create(name=name, position=position, is_builtin=True)
                self.stdout.write(f"Carrier: {name}")

        self.stdout.write(self.style.SUCCESS("Ready."))