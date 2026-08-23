/* Shop Trucks board. Vanilla JS, no build step. */
(function () {
  "use strict";

  var POLL_MS = 5000;

  var board = document.getElementById("board");
  if (!board) return;

  var searchInput = document.getElementById("search");
  var searchClear = document.getElementById("search-clear");
  var searchCount = document.getElementById("search-count");
  var toastEl = document.getElementById("toast");

  var cardModal = document.getElementById("card-modal");
  var cardForm = document.getElementById("card-form");
  var modalTitle = document.getElementById("modal-title");
  var formError = document.getElementById("form-error");
  var deleteBtn = document.getElementById("card-delete");
  var companySelect = document.getElementById("company-select");
  var companyNew = document.getElementById("company-new");
  var companyDrop = document.getElementById("company-drop");

  var confirmModal = document.getElementById("confirm-modal");
  var confirmTitle = document.getElementById("confirm-title");
  var confirmText = document.getElementById("confirm-text");
  var confirmWord = document.getElementById("confirm-word");
  var confirmInput = document.getElementById("confirm-input");
  var confirmError = document.getElementById("confirm-error");
  var confirmGo = document.getElementById("confirm-go");
  var confirmAction = null;

  var listModal = document.getElementById("list-modal");
  var listTitle = document.getElementById("list-title");
  var listKindRow = document.getElementById("list-kind-row");
  var listModalTitle = document.getElementById("list-modal-title");
  var listSave = document.getElementById("list-save");
  var listKind = document.getElementById("list-kind");
  var stickers = document.getElementById("stickers");
  var stickerToggle = document.getElementById("sticker-toggle");
  var stickerPreview = document.getElementById("sticker-preview");

  // Shown when the list has no sticker yet.
  var STICKER_ICON =
    '<svg viewBox="0 0 24 24" fill="none">' +
      '<path d="M21.5 12a9.5 9.5 0 1 0-9.5 9.5c.9 0 3.2-2.4 5.2-4.3 2-1.9 4.3-4.3 4.3-5.2z" fill="#FFC83D"/>' +
      '<path d="M12.4 21.5c.7-.2 2.7-2.2 4.4-3.9 1.8-1.7 3.9-3.7 4.2-4.4-2.6-.2-4.8.1-6.2 1.5-1.4 1.4-1.8 3.6-1.6 6.2z" fill="#F5A623"/>' +
      '<circle cx="8.8" cy="10" r="1.35" fill="#4A3A1B"/>' +
      '<circle cx="14.6" cy="10" r="1.35" fill="#4A3A1B"/>' +
      '<path d="M8.6 14.4a4.3 4.3 0 0 0 6.4.5" stroke="#4A3A1B" stroke-width="1.7" stroke-linecap="round"/>' +
    "</svg>";
  var listError = document.getElementById("list-error");

  var editingId = null;    // null while creating a card
  var targetListId = null;
  var renamingListId = null;  // null while creating a list
  var dragCardId = null;
  var version = board.dataset.version || "";
  var paused = false;      // polling must not overwrite an open form

  /* ------------------------------------------------------- helpers */

  function post(url, payload) {
    return fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": window.CSRF_TOKEN,
        "X-Requested-With": "XMLHttpRequest"
      },
      body: JSON.stringify(payload || {})
    }).then(function (res) {
      return res.json().then(function (body) {
        if (!res.ok) throw new Error(body.error || "Request failed");
        return body;
      });
    });
  }

  function toast(message) {
    toastEl.textContent = message;
    toastEl.classList.add("is-on");
    clearTimeout(toastEl._timer);
    toastEl._timer = setTimeout(function () {
      toastEl.classList.remove("is-on");
    }, 2800);
  }

  function esc(value) {
    var box = document.createElement("div");
    box.textContent = value == null ? "" : value;
    return box.innerHTML;
  }

  function columnEl(listId) {
    return board.querySelector('.column[data-list-id="' + listId + '"]');
  }

  function refreshCounts() {
    board.querySelectorAll(".column").forEach(function (col) {
      var stack = col.querySelector("[data-dropzone]");
      col.querySelector("[data-count]").textContent =
        stack.querySelectorAll(".card:not([hidden])").length;

      var placeholder = stack.querySelector(".empty");
      var hasAny = stack.querySelectorAll(".card").length > 0;
      if (hasAny && placeholder) placeholder.remove();
      if (!hasAny && !placeholder) {
        var p = document.createElement("p");
        p.className = "empty";
        p.textContent = "Drop a card here";
        stack.appendChild(p);
      }
    });
  }

  var TRUCK_ICON = '<svg class="v-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 17h4V5H2v12h3"/><path d="M20 17h2v-3.34a4 4 0 0 0-1.17-2.83L19 9h-5v8h2"/><circle cx="7.5" cy="17.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/></svg>';
  var TRAILER_ICON = '<svg class="v-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="18" height="9" rx="1"/><circle cx="7" cy="18" r="2"/><circle cx="14" cy="18" r="2"/></svg>';

  /* Build a card element from the JSON the server returns. Timestamps are
     already formatted server-side, so the browser timezone never disagrees. */
  function buildCard(data) {
    var el = document.createElement("article");
    el.className = "card tone-" + data.tone;
    el.draggable = true;
    el.tabIndex = 0;
    el.dataset.cardId = data.id;
    el.dataset.vehicle = data.vehicle;
    el.dataset.unit = data.unit || "";
    el.dataset.company = data.company || "";
    el.dataset.driver = data.driver || "";
    el.dataset.issue = data.issue || "";
    el.dataset.priority = data.priority;

    var pencil = '<button type="button" class="edit-btn" data-edit aria-label="Edit card">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg></button>';

    var head = '<div class="card-head">' +
      (data.vehicle === "trailer" ? TRAILER_ICON : TRUCK_ICON) +
      (data.unit ? '<span class="unit">' + esc(data.unit) + "</span>" : "") +
      (data.company ? '<span class="chip">' + esc(data.company) + "</span>" : "") +
      "</div>";

    var meta = '<div class="card-meta"><span>' + esc(data.created_label) + "</span>" +
      (data.driver ? "<span>· " + esc(data.driver) + "</span>" : "") + "</div>";

    var reopened = data.reopened_label
      ? '<div class="card-reopened">Reopened from Ready · ' + esc(data.reopened_label) + "</div>"
      : "";

    el.innerHTML = pencil + head + '<p class="card-issue">' + esc(data.issue) + "</p>" + meta + reopened;
    return el;
  }

  /* --------------------------------------------------------- search */

  function applySearch() {
    var term = (searchInput.value || "").trim().toLowerCase();
    searchClear.hidden = term === "";

    if (!term) {
      board.querySelectorAll(".card").forEach(function (c) { c.hidden = false; });
      searchCount.hidden = true;
      refreshCounts();
      return;
    }

    var found = 0;
    board.querySelectorAll(".card").forEach(function (c) {
      var haystack = [c.dataset.unit, c.dataset.company, c.dataset.driver,
                      c.dataset.issue, c.dataset.vehicle].join(" ").toLowerCase();
      var hit = haystack.indexOf(term) !== -1;
      c.hidden = !hit;
      if (hit) found++;
    });

    searchCount.hidden = false;
    searchCount.textContent = found ? found + " result" + (found > 1 ? "s" : "") : "No results";
    refreshCounts();
  }

  /* Wait for a pause in typing before filtering. Each keystroke resets the
     timer, so a mechanic can keep adding digits to a unit number without the
     board reshuffling under them mid-word. */
  var searchTimer = null;
  searchInput.addEventListener("input", function () {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(applySearch, 450);
  });

  searchInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { clearTimeout(searchTimer); applySearch(); }
  });

  // Clicking away counts as "done typing", so skip the remaining wait.
  searchInput.addEventListener("blur", function () {
    clearTimeout(searchTimer);
    applySearch();
  });
  searchClear.addEventListener("click", function () {
    clearTimeout(searchTimer);
    searchInput.value = "";
    applySearch();
    searchInput.focus();
  });

  /* ----------------------------------------------------- drag & drop */

  board.addEventListener("dragstart", function (e) {
    var card = e.target.closest(".card");
    if (!card) return;
    dragCardId = card.dataset.cardId;
    card.classList.add("is-dragging");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", dragCardId);
  });

  board.addEventListener("dragend", function (e) {
    var card = e.target.closest(".card");
    if (card) card.classList.remove("is-dragging");
    board.querySelectorAll(".is-over").forEach(function (c) { c.classList.remove("is-over"); });
    dragCardId = null;
  });

  board.addEventListener("dragover", function (e) {
    var column = e.target.closest(".column");
    if (!column || !dragCardId) return;
    e.preventDefault();
    board.querySelectorAll(".is-over").forEach(function (c) { c.classList.remove("is-over"); });
    column.classList.add("is-over");
  });

  board.addEventListener("drop", function (e) {
    var column = e.target.closest(".column");
    if (!column || !dragCardId) return;
    e.preventDefault();
    column.classList.remove("is-over");

    var stack = column.querySelector("[data-dropzone]");
    var moving = board.querySelector('.card[data-card-id="' + dragCardId + '"]');
    if (!moving) return;

    // Work out the slot from the pointer position, ignoring the card itself.
    var siblings = Array.prototype.filter.call(stack.querySelectorAll(".card"), function (c) {
      return c !== moving;
    });
    var index = siblings.length;
    for (var i = 0; i < siblings.length; i++) {
      var box = siblings[i].getBoundingClientRect();
      if (e.clientY < box.top + box.height / 2) { index = i; break; }
    }

    var listId = column.dataset.listId;
    var id = dragCardId;

    // Move it in the DOM straight away; the server has the final say.
    var placeholder = stack.querySelector(".empty");
    if (placeholder) placeholder.remove();
    stack.insertBefore(moving, siblings[index] || null);
    refreshCounts();

    post("/card/" + id + "/move/", { list_id: Number(listId), index: index })
      .then(function (res) {
        version = res.version;
        var fresh = buildCard(res.card);
        moving.replaceWith(fresh);

        // The server may have redirected a trailer away from Ready Trucks.
        if (res.redirected) {
          var realColumn = columnEl(res.card.list_id);
          if (realColumn) {
            var realStack = realColumn.querySelector("[data-dropzone]");
            var ph = realStack.querySelector(".empty");
            if (ph) ph.remove();
            realStack.insertBefore(fresh, realStack.firstChild);
            toast(res.card.vehicle === "trailer"
              ? "Trailer sent to Ready Trailers"
              : "Truck sent to Ready Trucks");
          }
        }
        applySearch();
        refreshCounts();
      })
      .catch(function () {
        toast("Could not move the card. Reloading…");
        setTimeout(function () { location.reload(); }, 1200);
      });
  });

  /* ------------------------------------------------------ list menu */

  function closeMenus() {
    board.querySelectorAll("[data-menu]").forEach(function (m) { m.hidden = true; });
    board.querySelectorAll("[data-menu-btn]").forEach(function (b) {
      b.setAttribute("aria-expanded", "false");
    });
  }

  function openListModal(mode, column) {
    paused = true;
    listError.hidden = true;

    listKindRow.hidden = false;
    if (mode === "rename") {
      renamingListId = column.dataset.listId;
      listModalTitle.textContent = "Edit list";
      listSave.textContent = "Save";
      listTitle.value = column.querySelector("[data-title]").textContent.trim();
      listKind.value = column.dataset.kind;
    } else {
      renamingListId = null;
      listModalTitle.textContent = "New list";
      listSave.textContent = "Create";
      listTitle.value = "";
      listKind.value = "active";
    }

    // Collapse the picker each time, so the form opens on the name field.
    stickers.hidden = true;
    stickerToggle.setAttribute("aria-expanded", "false");
    markSticker();
    listModal.showModal();
    setTimeout(function () { listTitle.select(); }, 40);
  }

  /* Highlight whichever sticker the name already starts with, and mirror it
     on the toggle so the current choice is visible while the grid is shut. */
  function markSticker() {
    var name = listTitle.value.trim();
    var picked = "";
    stickers.querySelectorAll("button").forEach(function (b) {
      var on = name.indexOf(b.dataset.sticker) === 0;
      b.classList.toggle("is-on", on);
      if (on) picked = b.dataset.sticker;
    });
    // The button shows the current pick, or the placeholder when there is
    // none, so the choice stays visible while the grid is closed.
    if (picked) {
      stickerPreview.textContent = picked;
    } else {
      stickerPreview.innerHTML = STICKER_ICON;
    }
  }

  /* Clicking a sticker swaps whatever sits at the front of the name, so a
     second click on the same one simply removes it. */
  stickers.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-sticker]");
    if (!btn) return;

    var bare = listTitle.value;
    stickers.querySelectorAll("button").forEach(function (b) {
      if (bare.indexOf(b.dataset.sticker) === 0) bare = bare.slice(b.dataset.sticker.length);
    });
    bare = bare.trim();

    listTitle.value = btn.classList.contains("is-on") ? bare : btn.dataset.sticker + " " + bare;
    markSticker();
    listTitle.focus();
  });

  listTitle.addEventListener("input", markSticker);

  stickerToggle.addEventListener("click", function () {
    var opening = stickers.hidden;
    stickers.hidden = !opening;
    stickerToggle.setAttribute("aria-expanded", String(opening));
  });

  function deleteList(column) {
    var id = column.dataset.listId;
    var full = column.querySelector("[data-title]").textContent.trim();
    var name = full.replace(/[^\p{L}\p{N} \-\/&.]/gu, "").replace(/\s+/g, " ").trim() || "DELETE";

    askConfirm({
      title: "Delete list",
      text: "This removes the column from the board. It cannot be undone.",
      word: name,
      run: function () {
        post("/list/" + id + "/delete/")
          .then(function () {
            column.remove();
            toast("List deleted");
          })
          .catch(function (err) {
            toast(err.message || "Could not delete the list");
          });
      }
    });
  }

  board.addEventListener("click", function (e) {
    var trigger = e.target.closest("[data-menu-btn]");
    if (trigger) {
      var menu = trigger.parentElement.querySelector("[data-menu]");
      var wasOpen = !menu.hidden;
      closeMenus();
      if (!wasOpen) {
        menu.hidden = false;
        trigger.setAttribute("aria-expanded", "true");
      }
      return;
    }

    var item = e.target.closest("[data-act]");
    if (!item) return;
    var column = item.closest(".column");
    closeMenus();

    var act = item.dataset.act;
    if (act === "rename") openListModal("rename", column);
    if (act === "delete") deleteList(column);
    if (act === "export") window.location.href = "/list/" + column.dataset.listId + "/export/";
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest(".menu-wrap")) closeMenus();
  });

  /* ---------------------------------------------------- card modal */

  function openCard(listId, cardEl) {
    paused = true;
    targetListId = listId;
    editingId = cardEl ? cardEl.dataset.cardId : null;
    formError.hidden = true;

    var f = cardForm;
    if (cardEl) {
      modalTitle.textContent = "Edit card";
      f.vehicle.value = cardEl.dataset.vehicle;
      f.unit.value = cardEl.dataset.unit;
      setCompany(cardEl.dataset.company);
      f.driver.value = cardEl.dataset.driver;
      f.issue.value = cardEl.dataset.issue;
      deleteBtn.hidden = false;
    } else {
      modalTitle.textContent = "New card";
      var kind = columnEl(listId).dataset.kind;
      f.vehicle.value = kind === "ready_trailers" ? "trailer" : "truck";
      f.unit.value = "";
      setCompany("");
      f.driver.value = "";
      f.issue.value = "";
      deleteBtn.hidden = true;
    }

    f.urgent.checked = cardEl ? cardEl.dataset.priority === "urgent" : false;

    cardModal.showModal();
    setTimeout(function () { f.unit.focus(); }, 40);
  }

  /* Pick the option when we know the company, otherwise fall back to the
     free-text box so a name typed once is never lost. */
  function setCompany(name) {
    companyNew.value = "";
    companyNew.hidden = true;
    var match = Array.prototype.some.call(companySelect.options, function (o) {
      return o.value === name;
    });
    if (name && match) {
      companySelect.value = name;
    } else if (name) {
      companySelect.value = "__new__";
      companyNew.hidden = false;
      companyNew.value = name;
    } else {
      companySelect.value = "";
    }
    refreshDrop();
  }

  /* The bin only makes sense for carriers staff added themselves; the
     standard list stays put. */
  function refreshDrop() {
    var opt = companySelect.selectedOptions[0];
    companyDrop.hidden = !(opt && opt.dataset.custom === "1");
  }

  companySelect.addEventListener("change", function () {
    var adding = companySelect.value === "__new__";
    companyNew.hidden = !adding;
    if (adding) companyNew.focus();
    else companyNew.value = "";
    refreshDrop();
  });

  companyDrop.addEventListener("click", function () {
    var opt = companySelect.selectedOptions[0];
    if (!opt || opt.dataset.custom !== "1") return;

    var id = opt.dataset.id;
    var name = opt.value;
    cardModal.close();

    askConfirm({
      title: "Remove company",
      text: "Cards using this carrier keep their unit and issue, but the company field is left blank.",
      word: name,
      run: function () {
        post("/company/" + id + "/delete/")
          .then(function (res) {
            opt.remove();
            setCompany("");
            // Cards still carry the old name on screen, so pull the board
            // again straight away instead of waiting for the next tick.
            version = res.version || "";
            poll();
            toast(name + " removed");
          })
          .catch(function (err) {
            toast(err.message || "Could not remove the company");
          });
      }
    });
  });

  /* A company saved once should be on the list next time, without a reload. */
  function rememberCompany(name, id) {
    if (!name) return;
    var known = Array.prototype.some.call(companySelect.options, function (o) {
      return o.value.toLowerCase() === name.toLowerCase();
    });
    if (known) return;
    var opt = document.createElement("option");
    opt.value = name;
    opt.textContent = name;
    opt.dataset.custom = "1";
    if (id) opt.dataset.id = id;
    companySelect.insertBefore(opt, companySelect.lastElementChild);
  }

  function closeModals() {
    if (cardModal.open) cardModal.close();
    if (listModal.open) listModal.close();
    if (confirmModal.open) confirmModal.close();
    paused = false;
  }

  /* Typing the exact unit or list name is the only way through, so a
     mis-click can never wipe someone's work. */
  function askConfirm(options) {
    paused = true;
    confirmAction = options.run;
    confirmTitle.textContent = options.title;
    confirmText.textContent = options.text;
    confirmWord.textContent = options.word;
    confirmInput.value = "";
    confirmError.hidden = true;
    confirmGo.disabled = true;
    confirmModal.showModal();
    setTimeout(function () { confirmInput.focus(); }, 40);
  }

  confirmInput.addEventListener("input", function () {
    confirmGo.disabled =
      confirmInput.value.trim().toLowerCase() !== confirmWord.textContent.trim().toLowerCase();
  });

  confirmInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !confirmGo.disabled) { e.preventDefault(); confirmGo.click(); }
  });

  confirmGo.addEventListener("click", function () {
    if (confirmGo.disabled || !confirmAction) return;
    var run = confirmAction;
    confirmAction = null;
    confirmModal.close();
    run();
  });

  confirmModal.addEventListener("close", function () {
    confirmAction = null;
    paused = cardModal.open || listModal.open;
  });

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-close]")) { closeModals(); return; }
    if (e.target.closest("[data-menu-btn]") || e.target.closest("[data-act]")) return;

    var addBtn = e.target.closest("[data-add-card]");
    if (addBtn) { openCard(addBtn.closest(".column").dataset.listId, null); return; }

    var pencil = e.target.closest("[data-edit]");
    if (pencil) {
      var owner = pencil.closest(".card");
      openCard(owner.closest(".column").dataset.listId, owner);
    }
  });

  cardModal.addEventListener("close", function () { paused = false; });
  listModal.addEventListener("close", function () { paused = false; });

  document.getElementById("card-save").addEventListener("click", function () {
    var f = cardForm;
    var payload = {
      vehicle: f.vehicle.value,
      unit: f.unit.value.trim(),
      company: (companySelect.value === "__new__" ? companyNew.value : companySelect.value).trim(),
      driver: f.driver.value.trim(),
      issue: f.issue.value.trim(),
      priority: f.urgent.checked ? "urgent" : "normal"
    };

    if (!payload.unit && !payload.issue) {
      formError.textContent = "Enter a unit number or describe the issue.";
      formError.hidden = false;
      f.unit.focus();
      return;
    }
    formError.hidden = true;

    var url = editingId ? "/card/" + editingId + "/update/" : "/card/create/";
    if (!editingId) payload.list_id = Number(targetListId);

    post(url, payload).then(function (res) {
      version = res.version;
      rememberCompany(res.card.company, res.card.company_id);
      var fresh = buildCard(res.card);

      if (editingId) {
        var old = board.querySelector('.card[data-card-id="' + editingId + '"]');
        var stayed = old && Number(old.closest(".column").dataset.listId) === res.card.list_id;
        if (stayed) {
          old.replaceWith(fresh);
        } else {
          if (old) old.remove();
          var moved = columnEl(res.card.list_id);
          if (moved) {
            var movedStack = moved.querySelector("[data-dropzone]");
            var mph = movedStack.querySelector(".empty");
            if (mph) mph.remove();
            movedStack.insertBefore(fresh, movedStack.firstChild);
          }
          toast("Card moved to the matching list");
        }
      } else {
        var col = columnEl(res.card.list_id);
        var stack = col.querySelector("[data-dropzone]");
        var ph = stack.querySelector(".empty");
        if (ph) ph.remove();
        stack.insertBefore(fresh, stack.firstChild);
        if (res.card.list_id !== Number(targetListId)) {
          toast("Sent to the list matching this vehicle");
        }
      }

      closeModals();
      applySearch();
      refreshCounts();
    }).catch(function () {
      formError.textContent = "Could not save. Check your connection and try again.";
      formError.hidden = false;
    });
  });

  deleteBtn.addEventListener("click", function () {
    if (!editingId) return;
    var id = editingId;
    var el = board.querySelector('.card[data-card-id="' + id + '"]');
    var word = (el && el.dataset.unit.trim()) || "DELETE";

    cardModal.close();
    askConfirm({
      title: "Delete card",
      text: "This removes the card from the board. It cannot be undone.",
      word: word,
      run: function () {
        post("/card/" + id + "/delete/").then(function (res) {
          version = res.version;
          var row = board.querySelector('.card[data-card-id="' + id + '"]');
          if (row) row.remove();
          refreshCounts();
          toast("Card deleted");
        }).catch(function () {
          toast("Could not delete the card");
        });
      }
    });
  });

  /* ---------------------------------------------------- list modal */

  document.getElementById("add-list-btn").addEventListener("click", function () {
    openListModal("create", null);
  });

  listSave.addEventListener("click", function () {
    var title = listTitle.value.trim();
    if (!title) {
      listError.textContent = "Enter a list name.";
      listError.hidden = false;
      listTitle.focus();
      return;
    }
    listError.hidden = true;

    if (renamingListId) {
      var id = renamingListId;
      post("/list/" + id + "/update/", { title: title, kind: listKind.value })
        .then(function (res) {
          // Behaviour decides where the column belongs, so a changed kind
          // means the whole row has to be laid out again.
          if (res.reordered) { location.reload(); return; }
          columnEl(id).querySelector("[data-title]").textContent = res.list.title;
          closeModals();
          toast("List updated");
        })
        .catch(function (err) {
          listError.textContent = err.message || "Could not rename the list.";
          listError.hidden = false;
        });
      return;
    }

    post("/list/create/", { title: title, kind: listKind.value })
      .then(function () { location.reload(); })
      .catch(function (err) {
        listError.textContent = err.message || "Could not create the list.";
        listError.hidden = false;
      });
  });

  /* ------------------------------------------------------- polling */

  /* Another mechanic's change reaches this screen within POLL_MS.
     The version string keeps the payload tiny when nothing moved. */
  function poll() {
    if (paused || document.hidden) return;

    fetch("/state/?v=" + encodeURIComponent(version), {
      headers: { "X-Requested-With": "XMLHttpRequest" }
    })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data.changed) return;
        version = data.version;

        data.lists.forEach(function (list) {
          var col = columnEl(list.id);
          if (!col) return;
          var stack = col.querySelector("[data-dropzone]");
          stack.innerHTML = "";
          if (!list.cards.length) {
            var p = document.createElement("p");
            p.className = "empty";
            p.textContent = "Drop a card here";
            stack.appendChild(p);
            return;
          }
          list.cards.forEach(function (card) { stack.appendChild(buildCard(card)); });
        });

        applySearch();
        refreshCounts();
      })
      .catch(function () { /* offline for a moment; try again next tick */ });
  }

  setInterval(poll, POLL_MS);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) poll();
  });

  /* -------------------------------------------------------- theme */

  var toggle = document.getElementById("theme-toggle");
  var saved = null;
  try { saved = localStorage.getItem("shop-theme"); } catch (err) { saved = null; }
  if (saved) document.documentElement.dataset.theme = saved;

  toggle.addEventListener("click", function () {
    var next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("shop-theme", next); } catch (err) { /* private mode */ }
  });

  /* ---------------------------------------------------- shortcuts */

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") { closeMenus(); closeModals(); return; }
    if (e.key === "/" && document.activeElement !== searchInput
        && !cardModal.open && !listModal.open && !confirmModal.open) {
      e.preventDefault();
      searchInput.focus();
    }
  });

  refreshCounts();
})();