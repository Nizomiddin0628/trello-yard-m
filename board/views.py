"""Views for the board: HTML pages plus small JSON endpoints for fetch()."""
import json
from io import BytesIO

from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import Activity, BoardList, Card, Company


def _json_body(request):
    try:
        return json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return {}


def _actor(request):
    return request.user if request.user.is_authenticated else None


def board_version():
    """Cheap fingerprint of board state, used by polling.

    Newest update timestamp plus row count catches edits, moves, creates and
    deletes without sending the whole board every few seconds.
    """
    agg = Card.objects.filter(is_archived=False).aggregate(
        n=Count("id"),
    )
    latest = Card.objects.filter(is_archived=False).order_by("-updated_at").first()
    stamp = latest.updated_at.timestamp() if latest else 0
    return f"{agg['n']}-{stamp:.6f}"


# Columns always read left to right as work flows: active bays first, then
# the finished lanes, then anything parked.
GROUP_ORDER = {
    BoardList.KIND_ACTIVE: 1,
    BoardList.KIND_READY_TRUCKS: 2,
    BoardList.KIND_READY_TRAILERS: 3,
    BoardList.KIND_READY: 4,
    BoardList.KIND_ON_HOLD: 5,
}


def reorder_lists():
    """Re-space every column so behaviour decides the group it sits in.

    Order inside a group is preserved, so renaming or adding a list never
    shuffles the columns a mechanic already knows.
    """
    rows = list(BoardList.objects.filter(is_archived=False))
    rows.sort(key=lambda r: (GROUP_ORDER.get(r.kind, 9), r.position, r.id))
    for index, row in enumerate(rows, start=1):
        if row.position != index:
            row.position = index
            row.save(update_fields=["position"])


def route_list(target_list, vehicle):
    """Send a card to the Ready column matching its vehicle type.

    Dropping a trailer on Ready Trucks would leave it in the wrong column, so
    the server corrects the destination instead of trusting the browser.
    """
    # A plain Ready lane takes whatever it is given; only the split
    # truck/trailer lanes correct the destination.
    if not target_list.routes_by_vehicle:
        return target_list
    wanted = (
        BoardList.KIND_READY_TRAILERS
        if vehicle == Card.VEHICLE_TRAILER
        else BoardList.KIND_READY_TRUCKS
    )
    if target_list.kind == wanted:
        return target_list
    return BoardList.objects.filter(kind=wanted, is_archived=False).first() or target_list


def _apply_timestamps(card, destination, touch=True):
    """Keep the card's clocks in step with the column it now sits in.

    `touch` is False when a save merely edits fields, so correcting a typo
    never makes a card look freshly moved.
    """
    now = timezone.now()
    was_ready = card.pk and card.board_list_id and card.completed_at is not None

    if destination.is_ready:
        if card.completed_at is None:
            card.completed_at = now
        # Back in a Ready column, so the reopened marker has served its purpose.
        card.left_ready_at = None
    else:
        if was_ready:
            card.left_ready_at = now
        card.completed_at = None

    if destination.kind == BoardList.KIND_ACTIVE and card.started_at is None:
        card.started_at = now
    if touch:
        card.moved_at = now


# ---------------------------------------------------------------- pages


def board(request):
    lists = (
        BoardList.objects.filter(is_archived=False)
        .prefetch_related("cards__company")
        .order_by("position", "id")
    )
    columns = []
    for row in lists:
        cards = [c for c in row.cards.all() if not c.is_archived]
        columns.append({"list": row, "cards": cards})

    return render(
        request,
        "board/board.html",
        {
            "columns": columns,
            "companies": Company.objects.filter(is_active=True),
            "vehicle_choices": Card.VEHICLE_CHOICES,
            "priority_choices": Card.PRIORITY_CHOICES,
            "version": board_version(),
        },
    )



def state(request):
    """Polling endpoint.

    The browser sends the version it already has. When nothing changed we
    answer with a tiny payload instead of the whole board.
    """
    current = board_version()
    if request.GET.get("v") == current:
        return JsonResponse({"changed": False, "version": current})

    payload = []
    lists = (
        BoardList.objects.filter(is_archived=False)
        .prefetch_related("cards__company")
        .order_by("position", "id")
    )
    for row in lists:
        payload.append(
            {
                "id": row.id,
                "title": row.title,
                "kind": row.kind,
                "cards": [c.as_dict() for c in row.cards.all() if not c.is_archived],
            }
        )
    return JsonResponse({"changed": True, "version": current, "lists": payload})


def _company_from_name(name):
    name = (name or "").strip()
    if not name:
        return None
    existing = Company.objects.filter(name__iexact=name).first()
    if existing:
        return existing
    # New names land after the regulars, in the order they were added.
    last = Company.objects.order_by("-position").first()
    return Company.objects.create(name=name, position=(last.position + 1) if last else 1)


@require_POST
def card_create(request):
    data = _json_body(request)
    target = get_object_or_404(BoardList, pk=data.get("list_id"))
    vehicle = data.get("vehicle", Card.VEHICLE_TRUCK)
    destination = route_list(target, vehicle)

    card = Card(
        board_list=destination,
        vehicle=vehicle,
        unit=(data.get("unit") or "").strip(),
        company=_company_from_name(data.get("company")),
        driver=(data.get("driver") or "").strip(),
        issue=(data.get("issue") or "").strip(),
        priority=data.get("priority", Card.PRIORITY_NORMAL),
        position=Card.top_position(destination.id),
        created_by=_actor(request),
    )
    _apply_timestamps(card, destination)
    card.save()

    Activity.objects.create(
        card=card, actor=_actor(request), verb="created", detail={"list": destination.title}
    )
    return JsonResponse({"ok": True, "card": card.as_dict(), "version": board_version()})


@require_POST
def card_update(request, pk):
    card = get_object_or_404(Card, pk=pk)
    data = _json_body(request)

    if "vehicle" in data:
        card.vehicle = data["vehicle"]
    if "unit" in data:
        card.unit = (data["unit"] or "").strip()
    if "company" in data:
        card.company = _company_from_name(data["company"])
    if "driver" in data:
        card.driver = (data["driver"] or "").strip()
    if "issue" in data:
        card.issue = (data["issue"] or "").strip()
    if "priority" in data:
        card.priority = data["priority"]

    # Changing a truck into a trailer while it sits in Ready Trucks would
    # strand it, so re-route on save too.
    destination = route_list(card.board_list, card.vehicle)
    if destination.id != card.board_list_id:
        card.board_list = destination
        card.position = Card.top_position(destination.id)
        _apply_timestamps(card, destination)
    card.save()

    Activity.objects.create(card=card, actor=_actor(request), verb="updated")
    return JsonResponse({"ok": True, "card": card.as_dict(), "version": board_version()})


@require_POST
def card_move(request, pk):
    card = get_object_or_404(Card, pk=pk)
    data = _json_body(request)
    target = get_object_or_404(BoardList, pk=data.get("list_id"))

    destination = route_list(target, card.vehicle)
    index = data.get("index")
    redirected = destination.id != target.id
    if redirected:
        index = 0

    previous = card.board_list
    card.board_list = destination
    card.position = Card.position_between(destination.id, index, exclude_id=card.id)
    _apply_timestamps(card, destination)
    card.save()

    Activity.objects.create(
        card=card,
        actor=_actor(request),
        verb="moved",
        detail={"from": previous.title, "to": destination.title},
    )
    return JsonResponse(
        {
            "ok": True,
            "card": card.as_dict(),
            "redirected": redirected,
            "version": board_version(),
        }
    )


@require_POST
def card_delete(request, pk):
    card = get_object_or_404(Card, pk=pk)
    card.is_archived = True
    card.save(update_fields=["is_archived", "updated_at"])
    return JsonResponse({"ok": True, "version": board_version()})


@require_POST
def list_create(request):
    data = _json_body(request)
    title = (data.get("title") or "").strip()
    if not title:
        return JsonResponse({"ok": False, "error": "Enter a list name"}, status=400)

    last = BoardList.objects.order_by("-position").first()
    row = BoardList.objects.create(
        title=title,
        kind=data.get("kind", BoardList.KIND_ACTIVE),
        position=(last.position + 1.0) if last else 1.0,
    )
    reorder_lists()
    return JsonResponse({"ok": True, "list": {"id": row.id, "title": row.title, "kind": row.kind}})


@require_POST
def list_update(request, pk):
    row = get_object_or_404(BoardList, pk=pk)
    data = _json_body(request)
    title = (data.get("title") or "").strip()
    if not title:
        return JsonResponse({"ok": False, "error": "Enter a list name"}, status=400)

    kind = data.get("kind", row.kind)
    if kind not in dict(BoardList.KIND_CHOICES):
        return JsonResponse({"ok": False, "error": "Unknown behaviour"}, status=400)

    kind_changed = kind != row.kind
    row.title = title
    row.kind = kind
    row.save(update_fields=["title", "kind"])

    if kind_changed:
        # The column changed meaning under its cards, so bring their clocks
        # in line. moved_at is left alone: nobody actually moved anything.
        for card in row.cards.filter(is_archived=False):
            _apply_timestamps(card, row, touch=False)
            card.save(update_fields=["completed_at", "left_ready_at", "started_at", "updated_at"])
        reorder_lists()

    return JsonResponse(
        {
            "ok": True,
            "list": {"id": row.id, "title": row.title, "kind": row.kind},
            "reordered": kind_changed,
        }
    )


@require_POST
def list_delete(request, pk):
    row = get_object_or_404(BoardList, pk=pk)

    # Deleting a column would take its cards with it, so make the user empty
    # it first rather than silently losing work.
    left = row.cards.filter(is_archived=False).count()
    if left:
        return JsonResponse(
            {"ok": False, "error": f"Move or delete its {left} card(s) first."}, status=400
        )
    if BoardList.objects.filter(is_archived=False).count() <= 1:
        return JsonResponse({"ok": False, "error": "Keep at least one list."}, status=400)

    row.is_archived = True
    row.save(update_fields=["is_archived"])
    return JsonResponse({"ok": True})


def list_export(request, pk):
    """Download one column as a real .xlsx workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    row = get_object_or_404(BoardList, pk=pk)
    cards = row.cards.filter(is_archived=False).select_related("company").order_by("position")

    wb = Workbook()
    ws = wb.active
    ws.title = row.title[:31] or "Export"

    headers = ["Unit", "Vehicle", "Company", "Driver", "Issue", "Created", "Completed"]
    ws.append(headers)

    head_fill = PatternFill("solid", fgColor="1F3A5F")
    for column in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=column)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = head_fill
        cell.alignment = Alignment(vertical="center")
    ws.freeze_panes = "A2"

    stamp = "%Y-%m-%d %H:%M"
    for card in cards:
        ws.append([
            card.unit,
            card.get_vehicle_display(),
            card.company.name if card.company else "",
            card.driver,
            card.issue,
            timezone.localtime(card.created_at).strftime(stamp),
            timezone.localtime(card.completed_at).strftime(stamp) if card.completed_at else "",
        ])

    widths = [14, 10, 14, 20, 62, 18, 18]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    for cell in ws["E"][1:]:
        cell.alignment = Alignment(wrap_text=True, vertical="top")

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    slug = "".join(ch if ch.isalnum() else "-" for ch in row.title).strip("-").lower()
    filename = f"{slug or 'list'}-{timezone.localdate()}.xlsx"

    response = HttpResponse(
        buffer.read(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response



@require_POST
def company_delete(request, pk):
    """Remove a carrier staff added themselves.

    Built-in names stay put, and any card pointing at the removed carrier is
    simply left blank rather than deleted along with it.
    """
    row = get_object_or_404(Company, pk=pk)
    if row.is_builtin:
        return JsonResponse(
            {"ok": False, "error": "This carrier is part of the standard list."}, status=400
        )

    # A plain .update() bypasses auto_now, which would leave the polling
    # fingerprint unchanged and every open board showing the old carrier.
    freed = Card.objects.filter(company=row).update(company=None, updated_at=timezone.now())
    name = row.name
    row.delete()
    return JsonResponse(
        {"ok": True, "name": name, "cards_cleared": freed, "version": board_version()}
    )