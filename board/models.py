"""Domain models for the truck and trailer shop board."""
from django.conf import settings
from django.db import models
from django.template.defaultfilters import date as date_filter


class Company(models.Model):
    """A carrier or owner the shop does work for: Munisa, UMT, OSC, Fairway."""

    name = models.CharField(max_length=80, unique=True)
    is_active = models.BooleanField(default=True)

    # Hand-ordered rather than alphabetical: the shop's regular carriers sit
    # at the top in the order staff actually think of them.
    position = models.FloatField(default=1000)

    # Seeded carriers are permanent; only names staff added themselves can
    # be removed again from the form.
    is_builtin = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.name


class BoardList(models.Model):
    """A column on the board.

    `kind` drives behaviour so it never depends on the title, which users can
    rename at any time.
    """

    KIND_ACTIVE = "active"
    KIND_READY_TRUCKS = "ready_trucks"
    KIND_READY_TRAILERS = "ready_trailers"
    KIND_READY = "ready"
    KIND_ON_HOLD = "on_hold"
    KIND_CHOICES = [
        (KIND_ACTIVE, "Active work"),
        (KIND_READY_TRUCKS, "Ready trucks"),
        (KIND_READY_TRAILERS, "Ready trailers"),
        (KIND_READY, "Ready"),
        (KIND_ON_HOLD, "On hold"),
    ]

    title = models.CharField(max_length=80)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default=KIND_ACTIVE)
    position = models.FloatField(default=0)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.title

    @property
    def is_ready(self):
        """Finished work: green cards, completed_at stamped, Excel export."""
        return self.kind in (self.KIND_READY_TRUCKS, self.KIND_READY_TRAILERS, self.KIND_READY)

    @property
    def routes_by_vehicle(self):
        """Only the split Ready lanes pull a card toward their vehicle type."""
        return self.kind in (self.KIND_READY_TRUCKS, self.KIND_READY_TRAILERS)


class Card(models.Model):
    """One unit of shop work: a truck or trailer with an issue to fix."""

    VEHICLE_TRUCK = "truck"
    VEHICLE_TRAILER = "trailer"
    VEHICLE_CHOICES = [(VEHICLE_TRUCK, "Truck"), (VEHICLE_TRAILER, "Trailer")]

    PRIORITY_URGENT = "urgent"
    PRIORITY_NORMAL = "normal"
    PRIORITY_CHOICES = [(PRIORITY_URGENT, "Urgent"), (PRIORITY_NORMAL, "Can wait")]

    board_list = models.ForeignKey(BoardList, on_delete=models.CASCADE, related_name="cards")
    vehicle = models.CharField(max_length=10, choices=VEHICLE_CHOICES, default=VEHICLE_TRUCK)
    unit = models.CharField(max_length=40, blank=True)
    company = models.ForeignKey(
        Company, on_delete=models.SET_NULL, null=True, blank=True, related_name="cards"
    )
    driver = models.CharField(max_length=120, blank=True)
    issue = models.TextField(blank=True)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES, default=PRIORITY_NORMAL)

    # Float positions let a card slot between two neighbours without
    # renumbering the whole column on every drag.
    position = models.FloatField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    # The face of the card shows when the work last changed hands, not when
    # the card was first typed in, because that is what the shop cares about.
    moved_at = models.DateTimeField(null=True, blank=True)

    # Set when a card is pulled back out of a Ready column, cleared once it
    # returns, so the board keeps showing the day the job was reopened.
    left_ready_at = models.DateTimeField(null=True, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_cards",
    )
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "-created_at"]
        indexes = [
            models.Index(fields=["unit"]),
            models.Index(fields=["board_list", "position"]),
            models.Index(fields=["completed_at"]),
        ]

    def __str__(self):
        return f"{self.unit or 'no unit'} - {self.issue[:40]}"

    @staticmethod
    def top_position(list_id):
        """Position that places a card above everything in the column."""
        first = Card.objects.filter(board_list_id=list_id).order_by("position").first()
        return (first.position - 1.0) if first else 1.0

    @staticmethod
    def position_between(list_id, index, exclude_id=None):
        """Float slot for dropping a card at `index` inside a column.

        Averaging neighbours means only the moved row is written, instead of
        renumbering the whole column on every drag.
        """
        rows = Card.objects.filter(board_list_id=list_id).order_by("position")
        if exclude_id:
            rows = rows.exclude(pk=exclude_id)
        rows = list(rows)
        if not rows:
            return 1.0
        if index is None or index >= len(rows):
            return rows[-1].position + 1.0
        if index <= 0:
            return rows[0].position - 1.0
        return (rows[index - 1].position + rows[index].position) / 2.0
    @property
    def stamp(self):
        """When this card last moved, falling back to when it was created."""
        return self.moved_at or self.created_at

    @property
    def tone(self):
        """Colour comes from placement, never stored on the card."""
        if self.board_list.is_ready:
            return "ready"
        if self.board_list.kind == BoardList.KIND_ON_HOLD:
            return "hold"
        return "urgent" if self.priority == self.PRIORITY_URGENT else "normal"

    def as_dict(self):
        """Shape sent to the browser. Kept in one place so JS never guesses."""
        return {
            "id": self.id,
            "list_id": self.board_list_id,
            "vehicle": self.vehicle,
            "unit": self.unit,
            "company": self.company.name if self.company else "",
            "company_id": self.company_id,
            "driver": self.driver,
            "issue": self.issue,
            "priority": self.priority,
            "tone": self.tone,
            "position": self.position,
            # Formatted here so a JS-rebuilt card matches a server-rendered one.
            "created_label": date_filter(self.stamp, "M j, H:i"),
            "reopened_label": date_filter(self.left_ready_at, "M j, H:i") if self.left_ready_at else "",
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class Activity(models.Model):
    """Append-only trail. Feeds the archive reports."""

    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    verb = models.CharField(max_length=40)
    detail = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "activities"

    def __str__(self):
        return f"{self.verb} #{self.card_id}"
