"""Create the five default columns and a handful of sample cards."""
from django.core.management.base import BaseCommand

from board.models import BoardList, Card, Company

LISTS = [
    ("In Yard", BoardList.KIND_ACTIVE, 1.0),
    ("In Progress", BoardList.KIND_ACTIVE, 2.0),
    ("Ready Trucks", BoardList.KIND_READY_TRUCKS, 3.0),
    ("Ready Trailers", BoardList.KIND_READY_TRAILERS, 4.0),
    ("On Hold / Outside Shop", BoardList.KIND_ON_HOLD, 5.0),
]

COMPANIES = ["Munisa", "UMT", "OSC", "Fairway", "Slate", "UM Cargo", "Shon", "X Road", "UGG"]

CARDS = [
    ("In Yard", "truck", "646", "MUNISA", "", "Oil change", "normal"),
    ("In Yard", "truck", "565771", "", "", "Air leak on the tire and from brake system, at Naper parking now", "normal"),
    ("In Yard", "trailer", "R559960", "", "", "Need to check trailer fully and do inbound inspection", "urgent"),
    ("In Yard", "trailer", "R5220154", "", "", "Need to check trailer ABS light", "urgent"),
    ("In Yard", "truck", "201", "UMT", "LUAY", "Owner Jahongir Kurbanov. Truck needs 3 brakes and is losing air. ETA tomorrow 13:00-14:00", "urgent"),
    ("In Progress", "truck", "613", "MUNISA", "", "Annual inspection and check A/C", "urgent"),
    ("In Progress", "trailer", "SL26029", "Cadence", "", "Check if it is necessary to fix some issues, then return to Cadence", "urgent"),
    ("Ready Trucks", "truck", "543", "UGG", "", "Oil change", "normal"),
    ("Ready Trucks", "truck", "609", "MUNISA", "", "Need to change all 8 tires", "normal"),
    ("Ready Trucks", "truck", "547", "UMT", "", "PM service, annual inspection, check all brakes, drive tires replacement", "normal"),
    ("Ready Trucks", "truck", "NK02", "UMT", "Khabirov Nuriddin", "Full inspection", "normal"),
    ("Ready Trailers", "trailer", "H10836", "", "", "Need to check the trailer fully / hub seal leaking", "normal"),
    ("Ready Trailers", "trailer", "F27156", "", "", "Need to check trailer fully and replace the damaged tires", "normal"),
    ("Ready Trailers", "trailer", "W93057", "XTRA", "", "Need to fix door and electrical cable connector repair", "normal"),
]


class Command(BaseCommand):
    help = "Seed the board with default lists, companies and sample cards."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true", help="Delete existing cards before seeding."
        )

    def handle(self, *args, **options):
        if options["reset"]:
            Card.objects.all().delete()
            self.stdout.write("Cleared existing cards.")

        lists = {}
        for title, kind, position in LISTS:
            row, created = BoardList.objects.get_or_create(
                title=title, defaults={"kind": kind, "position": position}
            )
            lists[title] = row
            if created:
                self.stdout.write(f"List: {title}")

        for name in COMPANIES:
            Company.objects.get_or_create(name=name)

        from django.utils import timezone

        made = 0
        for title, vehicle, unit, company, driver, issue, priority in CARDS:
            board_list = lists[title]
            if Card.objects.filter(unit=unit, board_list=board_list).exists():
                continue
            Card.objects.create(
                board_list=board_list,
                vehicle=vehicle,
                unit=unit,
                company=Company.objects.filter(name=company).first() if company else None,
                driver=driver,
                issue=issue,
                priority=priority,
                position=Card.top_position(board_list.id),
                completed_at=timezone.now() if board_list.is_ready else None,
            )
            made += 1

        self.stdout.write(self.style.SUCCESS(f"Done. {made} cards created."))
