"""Tk widget integration checks; run with xvfb-run when no display is available."""

import os
import tkinter as tk
from unittest.mock import Mock

import pytest

from dnsmgr import backend, dialogs, i18n, icons, mainwindow

pytestmark = pytest.mark.skipif(not os.environ.get("DISPLAY"), reason="requires X display")


@pytest.fixture
def window(monkeypatch):
    i18n.setup("en")
    root = tk.Tk()
    monkeypatch.setattr(mainwindow.MainWindow, "_startup", lambda self: None)
    monkeypatch.setattr(mainwindow.messagebox, "showerror", Mock())
    monkeypatch.setattr(mainwindow.messagebox, "showwarning", Mock())
    monkeypatch.setattr(mainwindow.messagebox, "showinfo", Mock())
    icons._cache.clear()
    app = mainwindow.MainWindow(root)
    root.update()
    yield root, app
    icons._cache.clear()
    for alarm in root.tk.call("after", "info"):
        root.after_cancel(alarm)
    root.destroy()


def test_real_tree_clears_records_and_disables_edits_on_load_error(window):
    root, app = window
    st = mainwindow.ServerState(Mock(), "admin", False)
    st.forward = ["a.test", "b.test"]
    app.servers["dc"] = st
    app._add_server_node("dc")

    def complete(work, done, status):
        app._set_busy(True)
        try:
            result, error = work(), None
        except Exception as exc:
            result, error = None, exc
        app._task_queue.put((error, result, done))
        app._poll_queue()

    app.run_async = complete
    st.backend.get_node.return_value = {"folders": [], "records": [{
        "name": "host", "full_name": "host", "type_name": "A",
        "data": "192.0.2.1", "ttl": 900, "raw": backend.ARecord("192.0.2.1"),
    }]}
    app.tree.selection_set("zone|dc|a.test")
    root.update()
    app.records.selection_set("0")
    root.update()
    assert str(app.btn_del_rec.cget("state")) == "normal"
    st.backend.get_node.side_effect = RuntimeError("RPC failed")
    app.tree.selection_set("zone|dc|b.test")
    root.update()
    assert not app.records.get_children()
    assert st.zone is None
    assert str(app.btn_del_rec.cget("state")) == "disabled"
    assert str(app.btn_new_rec.cget("state")) == "disabled"


@pytest.mark.parametrize("confirm", [False, True])
def test_real_delete_dialog_enter_defaults_to_cancel(window, monkeypatch, confirm):
    root, _app = window
    monkeypatch.setattr(dialogs.DeleteConfirmDialog, "wait_window", lambda self, *args: None)
    dialog = dialogs.DeleteConfirmDialog(root, [
        {"name": "host", "type_name": "A", "data": "192.0.2.1"},
    ])
    root.update()
    button = dialog.ok_btn if confirm else dialog.cancel_btn
    button.focus_force()
    root.update()
    button.event_generate("<Return>")
    root.update()
    assert dialog.result is (True if confirm else None)


def test_real_txt_dialog_keeps_open_on_invalid_length(window, monkeypatch):
    root, _app = window
    monkeypatch.setattr(dialogs.RecordDialog, "wait_window", lambda self, *args: None)
    raw = backend.TXTRecord(["old"])
    rec = {"type_name": "TXT", "name": "txt", "ttl": 900,
           "fields": backend.record_fields(raw)}
    dialog = dialogs.RecordDialog(root, "example.test", False, record=rec)
    dialog._field_vars["text"].set("x" * 256)
    dialog._on_ok()
    assert dialog.winfo_exists()
    assert dialog.result is None
    mainwindow.messagebox.showwarning.assert_called_once()
    dialog.destroy()
