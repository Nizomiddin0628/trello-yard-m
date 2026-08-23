from django.urls import path

from . import views

app_name = "board"

urlpatterns = [
    path("", views.board, name="board"),
    path("state/", views.state, name="state"),
    path("card/create/", views.card_create, name="card_create"),
    path("card/<int:pk>/update/", views.card_update, name="card_update"),
    path("card/<int:pk>/move/", views.card_move, name="card_move"),
    path("card/<int:pk>/delete/", views.card_delete, name="card_delete"),
    path("company/<int:pk>/delete/", views.company_delete, name="company_delete"),
    path("list/create/", views.list_create, name="list_create"),
    path("list/<int:pk>/update/", views.list_update, name="list_update"),
    path("list/<int:pk>/delete/", views.list_delete, name="list_delete"),
    path("list/<int:pk>/export/", views.list_export, name="list_export"),
]