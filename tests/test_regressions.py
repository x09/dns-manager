"""Regression tests: real Samba/urwid objects, no network or user configuration."""

import gettext
import queue
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from samba.dcerpc import dnsserver
from samba.ndr import ndr_pack, ndr_unpack

from dnsmgr import backend, i18n, kerberos
from dnsmgr import dialogs as gui_dialogs
from dnsmgr import mainwindow as gui
from dnsmgr.tui import dialogs
from dnsmgr.tui.app import App
from dnsmgr.tui.model import ServerState


@pytest.fixture(autouse=True)
def language():
    i18n.setup("en")


def record(name="host", ip="192.0.2.1"):
    raw = backend.ARecord(ip)
    return {"name": name, "full_name": name, "type_name": "A",
            "data": ip, "ttl": 900, "raw": raw, "fields": {"ip": ip}}


def node(records=(), folders=()):
    return {"records": list(records), "folders": list(folders)}


@pytest.mark.parametrize("parts", [
    ['hello "world" tail'], [r"path\to\host", "second string"],
    [" leading and trailing ", "", "line\nbreak"], ["кириллица", "é" * 127],
    ["a" * 255, "b" * 255],
])
def test_txt_round_trip_including_rpc_serialization(parts):
    rec = backend.build_record("TXT", {"text": backend.format_txt(parts)}, 900)
    # Validate actual wire encoding, not only the editor's representation.
    rec = ndr_unpack(dnsserver.DNS_RPC_RECORD, ndr_pack(rec))
    assert [s.str for s in rec.data.str] == parts
    rebuilt = backend.build_record("TXT", backend.record_fields(rec), 900)
    assert [s.str for s in rebuilt.data.str] == parts
    assert backend.record_display_data(rebuilt) == backend.format_txt(parts)


def test_txt_plain_text_preserves_embedded_quotes():
    value = 'hello "world" tail'
    rec = backend.build_record("TXT", {"text": value}, 900)
    assert [s.str for s in rec.data.str] == [value]


@pytest.mark.parametrize("value", ['"unfinished', '"one" junk', '"one""two"'])
def test_invalid_quoted_txt_is_rejected(value):
    with pytest.raises(backend.DnsBackendError):
        backend.build_record("TXT", {"text": value}, 900)


@pytest.mark.parametrize("value", ["x" * 256, "é" * 128])
def test_txt_length_is_validated_in_bytes(value):
    with pytest.raises(backend.DnsBackendError, match="255"):
        backend.build_record("TXT", {"text": value}, 900)


def test_zone_export_visits_each_record_once():
    def rpc_node(name, children, records):
        return NS(dnsNodeName=NS(str=name), dwChildCount=children,
                  wRecordCount=len(records), records=records)

    branch = [backend.ARecord("192.0.2.1"), backend.ARecord("192.0.2.2")]
    leaf = [backend.ARecord("192.0.2.3")]
    answers = {
        "@": [rpc_node("branch", 1, branch)],
        "branch": [rpc_node("@", 1, branch), rpc_node("leaf", 0, leaf)],
    }
    rpc = Mock()
    rpc.DnssrvEnumRecords2.side_effect = lambda *args: (0, NS(rec=answers[args[4]]))
    be = backend.DnsBackend()
    be.server, be.dns_conn = "fake", rpc
    result = be.iter_zone_records("example.test")
    assert [(r["export_name"], r["data"]) for r in result] == [
        ("branch", "192.0.2.1"), ("branch", "192.0.2.2"),
        ("leaf.branch", "192.0.2.3"),
    ]


def test_ticket_detection_timeout_is_nonfatal(monkeypatch):
    monkeypatch.setattr(kerberos.subprocess, "run", Mock(
        side_effect=subprocess.TimeoutExpired("klist", 4)))
    assert kerberos.has_ticket() is False


@pytest.fixture
def app():
    app = App()
    app.show_error = Mock()
    app.show_info = Mock()
    app.run_async = lambda work, done, status: done(work())
    for addr in ("dc1", "dc2"):
        be = Mock()
        be.get_node.return_value = node([record()])
        be.list_zones.return_value = (["example.test"], [])
        st = ServerState(be, "admin", False)
        st.forward = ["example.test"]
        app.model.add_server(addr, st)
    app.active, app.cur_zone = "dc1", "example.test"
    app.records = [record()]
    app.marked = {0}
    app.rebuild_tree()
    app.fill_records()
    yield app
    app.loop.remove_watch_pipe(app._pipe)


def focus_tree(app, iid):
    app.tree_list.focus_position = next(
        i for i, row in enumerate(app.tree_walker) if row.data["iid"] == iid)


def test_tui_server_switch_cannot_delete_previous_servers_records(app):
    focus_tree(app, "srv|dc2")
    app.on_tree_enter()
    assert (app.active, app.cur_zone, app.records, app.marked) == ("dc2", None, [], set())
    app.action_delete_records()
    for st in app.model.servers.values():
        st.backend.delete_record.assert_not_called()
    app.load_node("dc2", "example.test", "")
    app.marked = {0}
    app.action_delete_records()
    app.loop.widget.top_w.close(True)
    app.model.servers["dc2"].backend.delete_record.assert_called_once()
    app.model.servers["dc1"].backend.delete_record.assert_not_called()


def test_tui_result_from_other_server_does_not_replace_records(app):
    original = app.records
    app._apply_node("dc2", "example.test", "", node([record("other")]))
    assert app.records is original


def test_tui_new_zone_uses_focused_server(app):
    focus_tree(app, "zone|dc2|example.test")
    app.action_new_zone()
    dialog = app.loop.widget.top_w
    dialog.ed_value.set_edit_text("new.test")
    dialog.close(True)
    app.model.servers["dc2"].backend.create_zone.assert_called_once_with("new.test")
    app.model.servers["dc1"].backend.create_zone.assert_not_called()


def test_tui_refresh_clears_removed_zone(app):
    app.model.servers["dc1"].backend.list_zones.return_value = ([], [])
    app.action_refresh()
    assert app.cur_zone is None and not app.records and not app.marked


def test_tui_busy_rejects_edit_and_disconnect(app):
    app.busy = True
    app.columns.focus_position = 1
    app.on_key("enter")
    app._dispatch("f8")
    app.action_disconnect()
    assert not app._dialog_stack


@pytest.mark.parametrize("kind", ["base", "confirm", "delete", "export", "connect"])
def test_cancel_button_and_escape_return_none(app, monkeypatch, kind):
    monkeypatch.setattr(dialogs.config, "load_servers", lambda: [])
    monkeypatch.setattr(dialogs.kerberos, "has_ticket", lambda: False)
    result = Mock()
    factories = {
        "base": lambda: dialogs.Dialog(app, "Test", [], on_close=result),
        "confirm": lambda: dialogs.ConfirmDialog(app, "Test", "Text", result),
        "delete": lambda: dialogs.DeleteConfirmDialog(app, [record()], 0, result),
        "export": lambda: dialogs.ExportDialog(app, "test.csv", result),
        "connect": lambda: dialogs.ConnectDialog(app, result),
    }
    dialog = factories[kind]()
    app.open_dialog(dialog)
    dialog.render((dialog.width, dialog.height), True)
    cancel = dialog.listbox.body[-1].contents[-1][0].base_widget
    cancel.keypress((12,), "enter")
    result.assert_called_once_with(None)
    assert not app._dialog_stack
    result.reset_mock()
    dialog = factories[kind]()
    app.open_dialog(dialog)
    dialog.keypress((dialog.width, dialog.height), "esc")
    result.assert_called_once_with(None)


@pytest.mark.parametrize("kind", ["confirm", "delete"])
def test_tui_destructive_confirmation_defaults_to_cancel(app, kind):
    result = Mock()
    dialog = (dialogs.ConfirmDialog(app, "Test", "Text", result) if kind == "confirm"
              else dialogs.DeleteConfirmDialog(app, [record()], 0, result))
    app.open_dialog(dialog)
    dialog.keypress((dialog.width, dialog.height), "enter")
    result.assert_called_once_with(None)


def test_long_txt_in_tui_shows_validation_error(app):
    raw = backend.TXTRecord(["old"])
    app.records = [{**record(), "type_name": "TXT", "raw": raw,
                    "fields": backend.record_fields(raw)}]
    app._record_focused = lambda: 0
    app.action_edit_record()
    dialog = app.loop.widget.top_w
    dialog._edits["text"].set_edit_text("a" * 256)
    dialog.close(True)
    app.show_error.assert_called_once()
    app.model.servers["dc1"].backend.replace_record.assert_not_called()


@pytest.mark.parametrize("answer", [None, True])
def test_export_requires_overwrite_confirmation(app, tmp_path, answer):
    app.columns.focus_position = 1
    path = tmp_path / "existing.csv"
    path.write_text("existing data\n")
    app.action_export()
    dialog = app.loop.widget.top_w
    dialog.ed_path.set_edit_text(str(path))
    dialog.close(True)
    assert isinstance(app.loop.widget.top_w, dialogs.ConfirmDialog)
    assert path.read_text() == "existing data\n"
    app.loop.widget.top_w.close(answer)
    assert (path.read_text() == "existing data\n") is (answer is None)


def test_export_exclusive_create_preserves_file_created_after_dialog(tmp_path):
    path = tmp_path / "race.csv"
    path.write_text("keep me")
    with pytest.raises(FileExistsError):
        App._write_csv(path, [("host", "A", "192.0.2.1")])
    assert path.read_text() == "keep me"


def test_left_export_uses_focused_zone_and_server(app, tmp_path):
    focus_tree(app, "zone|dc2|example.test")
    app.model.servers["dc2"].backend.iter_zone_records.return_value = [record("other")]
    app.action_export()
    dialog = app.loop.widget.top_w
    path = tmp_path / "zone.csv"
    dialog.ed_path.set_edit_text(str(path))
    dialog.close(True)
    app.model.servers["dc2"].backend.iter_zone_records.assert_called_once_with("example.test")
    assert "other" in path.read_text()


@pytest.fixture
def gui_app(monkeypatch):
    """Run real GUI handlers without creating windows or touching a display."""
    app = object.__new__(gui.MainWindow)
    app.active = "dc"
    st = gui.ServerState(Mock(), "admin", False)
    st.zone, st.records = "a.test", [record()]
    app.servers = {"dc": st}
    app._busy = False
    app._pending_tree_select = False
    app._task_queue = queue.Queue()
    app.root = Mock()
    app.tree = Mock()
    app.tree.selection.return_value = ("zone|dc|b.test",)
    app.records = Mock()
    app.records.selection.return_value = ()
    app._update_actions = Mock()
    app._update_status = Mock()
    app._update_tree_children = Mock()
    app._fill_records_pane = Mock()
    app._set_busy = lambda busy, status=None: setattr(app, "_busy", busy)
    monkeypatch.setattr(gui.messagebox, "showerror", Mock())
    monkeypatch.setattr(gui.messagebox, "showinfo", Mock())
    return app


def test_gui_failed_load_clears_previous_zone(gui_app):
    app = gui_app
    st = app.servers["dc"]

    def fail(work, done, status):
        app._set_busy(True)
        app._task_queue.put((RuntimeError("RPC failed"), None, done))
        app._poll_queue()

    app.run_async = fail
    app._on_tree_select()
    assert st.zone is None and st.records == [] and st.folders == []
    app.action_edit_record()
    app.action_delete_record()
    st.backend.replace_record.assert_not_called()
    st.backend.delete_record.assert_not_called()


def test_gui_only_commits_context_after_success(gui_app):
    app = gui_app
    callbacks = []
    app.run_async = lambda work, done, status: callbacks.append(done)
    app._on_tree_select()
    st = app.servers["dc"]
    assert st.zone is None and not st.records
    callbacks.pop()(node([record("new")]))
    assert st.zone == "b.test" and st.records[0]["name"] == "new"


def test_gui_discards_result_if_selection_changed(gui_app):
    app = gui_app
    callbacks = []
    app.run_async = lambda work, done, status: callbacks.append(done)
    app._on_tree_select()
    app.tree.selection.return_value = ("zone|dc|c.test",)
    callbacks.pop()(node([record("old-result")]))
    assert not app.servers["dc"].records
    assert app.servers["dc"].zone is None


def test_gui_busy_selection_is_processed_after_rpc(gui_app):
    app = gui_app
    app._busy = True
    app._on_tree_select()
    assert app._pending_tree_select
    assert app.servers["dc"].zone == "a.test"
    app._load_node = Mock()
    app._task_queue.put((None, None, None))
    app._poll_queue()
    app._load_node.assert_called_once_with("dc", "b.test", "")
    assert app.servers["dc"].zone is None


@pytest.mark.parametrize("focused", ["cancel", "list", "ok"])
def test_gui_delete_enter_only_confirms_focused_ok(focused):
    fake = NS(ok_btn=Mock(), cancel_btn=Mock(), _on_ok=Mock(), _on_cancel=Mock())
    fake.focus_get = lambda: {"cancel": fake.cancel_btn, "ok": fake.ok_btn}.get(focused)
    gui_dialogs.DeleteConfirmDialog.focus_first(fake)
    fake.cancel_btn.focus_set.assert_called_once()
    gui_dialogs.DeleteConfirmDialog._on_return(fake)
    assert fake._on_ok.called is (focused == "ok")
    assert fake._on_cancel.called is (focused != "ok")


def test_compiled_translations_include_new_validation_and_confirmation():
    root = Path(__file__).resolve().parents[1]
    for lang in ("ru", "en"):
        with (root / "dnsmgr/locale" / lang / "LC_MESSAGES/dnsmgr.mo").open("rb") as f:
            translation = gettext.GNUTranslations(f)
        for key in ("err.txt_syntax", "err.txt_too_long", "msg.export_overwrite"):
            assert translation.gettext(key) != key
