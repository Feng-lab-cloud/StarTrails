"""t6 独立复核：对复测采集的“实际值”逐项作断言，而非只看采集脚本退出码。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "qa"
obs = json.loads((QA / "results-check" / "observations.json").read_text(encoding="utf-8"))
flow = json.loads((QA / "results-check-flow" / "ui.json").read_text(encoding="utf-8"))
ui = json.loads((QA / "results-check-ui" / "ui.json").read_text(encoding="utf-8"))
vault = json.loads((QA / "results-check-creds" / "vault.json").read_text(encoding="utf-8"))

rows: list[tuple[str, bool, str]] = []


def ck(label: str, cond: bool, got: object = "") -> None:
    rows.append((label, bool(cond), str(got)[:160]))


# ---- A: acceptance actual values, observations.json ----
ck("A01 after_sample real counts zero", all(v == 0 for v in obs["A01"]["after_sample"].values()), obs["A01"]["after_sample"])
ck("A01 sample 7/6/3", obs["A01"]["sample"]["grades"] == 7 and obs["A01"]["sample"]["events"] == 6 and obs["A01"]["sample"]["people"] == 3)
ck("A01 sample has no reviews/files", obs["A01"]["sample"]["reviews"] == 0 and obs["A01"]["sample"]["files"] == 0)
ck("A01 search_real zero", obs["A01"]["search_real"] == 0)
ck("A02 G-0001 75%", obs["A02"]["points"][0] == ["G-0001", 75.0, None], obs["A02"]["points"][0])
ck("A02 G-0002 80% +5pp", obs["A02"]["points"][1] == ["G-0002", 80.0, 5.0], obs["A02"]["points"][1])
ck("A02 goal gap 5.0", obs["A02"]["gap"] == 5.0, obs["A02"]["gap"])
ck("A03 linked G-0002,P-0001 + synced/verified/same", obs["A03"]["linked"] == ["G-0002", "P-0001"] and obs["A03"]["state"] == "synced" and obs["A03"]["verified"] is True and obs["A03"]["same"] is True and obs["A03"]["source"] == "cloud", obs["A03"])
ck("A04 links F-0001,G-0002,P-0001 (3)", obs["A04"]["links"] == ["F-0001", "G-0002", "P-0001"])
ck("A04 file_links both directions", obs["A04"]["file_links"] == ["E-0001", "G-0002", "P-0001"], obs["A04"]["file_links"])
ck("A04 planned 45, subject 数学, tags 函数, follow_up 10-01", obs["A04"]["planned"] == 45 and obs["A04"]["subject"] == "数学" and obs["A04"]["tags"] == ["函数"] and obs["A04"]["follow_up"] == "2026-10-01")
ck("A05 actual=40 planned=45, day total1 done1", obs["A05"]["actual"] == 40 and obs["A05"]["day"]["actual_minutes"] == 40 and obs["A05"]["day"]["planned_minutes"] == 45 and obs["A05"]["day"]["total"] == 1 and obs["A05"]["day"]["done"] == 1)
ck("A05 timeline1, month/matches E-0001, negative []", obs["A05"]["timeline"] == 1 and obs["A05"]["month"] == ["E-0001"] and obs["A05"]["matches"] == ["E-0001"] and obs["A05"]["negative"] == [])
for k, v in (("A06 2026-09-30", obs["A06 2026-09-30"]), ("A06 2026-09", obs["A06 2026-09"])):
    ck(k + " stats [1,40,45]", v["stats"] == [1, 40, 45], v["stats"])
    ck(k + " sources include E-0001", v["source"]["completed_count"] == ["E-0001"] and v["source"]["actual_minutes"] == ["E-0001"] and v["source"]["planned_minutes"] == ["E-0001"])
    ck(k + " hand/export/parallel", v["handwriting"] is True and v["export"] is True and v["parallel"] is True)
ck("B01 summary total7 ok1 absent1 dup2 invalid3", obs["B01"]["summary"] == {"total": 7, "ok": 1, "absent": 1, "duplicate": 2, "invalid": 3}, obs["B01"]["summary"])
ck("B01 average 78.33, 3 trend points", obs["B01"]["stats"]["average_rate"] == 78.33 and obs["B01"]["trend_points"] == 3, (obs["B01"]["stats"]["average_rate"], obs["B01"]["trend_points"]))
ck("B02 moved E-0001 links same", obs["B02"]["moved"] == "E-0001" and obs["B02"]["links"] == ["F-0001", "G-0002", "P-0001"])
ck("B02 old Sep 0s vs new Oct 1/40/45", obs["B02"]["old"] == [[0, 0, 0], [0, 0, 0]] and obs["B02"]["new"] == [[1, 40, 45], [1, 40, 45]], (obs["B02"]["old"], obs["B02"]["new"]))
ck("B02 old_versions equal new; handwriting; grade Sep", obs["B02"]["old_versions"] == [[1, 40, 45], [1, 40, 45]] and obs["B02"]["handwriting"] is True and obs["B02"]["grade"] == "2026-09-30")
ck("B03 dismiss 409 add0; monthly 200", obs["B03 dismissed"] == {"status": 409, "added": 0} and obs["B03 monthly"] == {"status": 200})
ck("B03 dismiss_events 1 → after twice 2, task 10-01 minutes 40", obs["B03"]["dismiss_events"] == 1 and obs["B03"]["after_confirm_twice"] == 2 and obs["B03"]["task"] == "2026-10-01" and obs["B03"]["minutes"] == 40)
ck("B04 states failed failed synced; 2 versions; unlinked retained", obs["B04"]["states"] == ["failed", "failed", "synced"] and obs["B04"]["versions"] == 2 and obs["B04"]["v1"] and obs["B04"]["v2"] and obs["B04"]["unlinked"] == ["G-0002", "P-0001"])
ck("B05 edit readback/timeline/today note", all(obs["B05 edit"][k] for k in ("readback", "timeline_has_note", "today_has_note")))
ck("X merge 422 before/after 2", obs["X merge"]["status"] == 422 and obs["X merge"]["before"] == 2 and obs["X merge"]["after"] == 2, obs["X merge"])
ck("X atomic all 400 except missing 404; counts unchanged; link retained", obs["X atomic"]["event"] == 400 and obs["X atomic"]["file"] == 400 and obs["X atomic"]["patch"] == 400 and obs["X atomic"]["missing_material"] == 404 and obs["X atomic"]["before"] == obs["X atomic"]["after"] and obs["X atomic"]["title_retained"] is True and obs["X atomic"]["original_links"] == ["F-0001", "G-0002", "P-0001"], obs["X atomic"])
ck("X concurrent all 8 confirmed, added1", set(obs["X concurrent"]["states"]) == {"confirmed"} and len(obs["X concurrent"]["states"]) == 8 and obs["X concurrent"]["added"] == 1, obs["X concurrent"])
ck("X origin statuses exact", obs["X origin"]["statuses"] == {"Origin https://example.invalid": 403, "Origin http://127.0.0.1:8000": 200, "Origin http://127.0.0.1:8001": 403, "Origin https://127.0.0.1:8000": 403, "Referer http://localhost:8001/": 403, "Host example.invalid": 403, "Sec-Fetch-Site cross-site": 403}, obs["X origin"]["statuses"])
ck("X 422 no input reflection", obs["X 422"] == {"status": 422, "reflected": False})
ck("X scope sample search/reviews 0; sample person P-0002", obs["X scope"] == {"sample_search": 0, "sample_reviews": 0, "sample_person": "P-0002"})
ck("X credentials auth 0; http save 400", all(obs["X credentials"][k] == 0 for k in ("ai_redirect_auth", "webdav_redirect_auth", "webdav_on_change_auth")) and obs["X credentials"]["http_ai_save"] == 400 and obs["X credentials"]["http_cloud_save"] == 400)
ck("X restore safe unchanged/revoked/excluded/refused", obs["X restore safe"]["ai_unchanged"] and obs["X restore safe"]["dav_unchanged"] and obs["X restore safe"]["still_revoked"] and all(v == 400 for v in obs["X restore safe"]["refused"].values()), obs["X restore safe"])
ck("X disconnected delete 409 still synced present", obs["X disconnected-delete"] == {"status": 409, "state": "synced", "remote_still_present": True})
ck("C01 failure set all failed and stats retained, editable", all(v[0] == "failed" for v in obs["C01"]["failures"].values() if isinstance(v, list)) and obs["C01"]["stats"] == [1, 40, 45] and obs["C01"]["editable"] is True, obs["C01"])
for k in ("C02 R-0001", "C02 R-0002"):
    v = obs[k]
    ck(k + " cancel0 calls1 matches marker0 adopted false", v["cancel"] == 0 and v["calls"] == 1 and v["matches"] is True and v["marker_hits"] == 0 and v["adopted"] is False and v["local"] == [1, 40, 45], v)
ck("C02 free text scanner passed leaks0 calls1", obs["C02 free text"]["scanner"] == {"checked_values": 3, "leaks": 0, "status": "passed"} and obs["C02 free text"]["status"] == 200 and obs["C02 free text"]["calls"] == 1 and obs["C02 free text"]["marker_hits"] == 0)
ck("C03 plaintexts false, public/backup leak false, switch/cleared no test", obs["C03"]["test_ok"] is True and obs["C03"]["ai_webdav_plain"] == [False, False] and obs["C03"]["public_leak"] is False and obs["C03"]["backup_leak"] is False and obs["C03 switch"]["needs_confirmation"] is True and obs["C03 switch"]["test"] is False and obs["C03 switch"]["sent"] == 0 and obs["C03 cleared"]["test"] is False)
ck("M01 protocol tools 6 ids event rate daily/monthly 40 source private_leak false", obs["M01"]["protocol"] == "2024-11-05" and len(obs["M01"]["tools"]) == 6 and obs["M01"]["event"] == "E-0001" and obs["M01"]["rate"] == 80.0 and obs["M01"]["daily"]["actual_minutes"] == 40 and obs["M01"]["monthly"]["actual_minutes"] == 40 and obs["M01"]["summary_has_source"] is True and obs["M01"]["private_leak"] is False, obs["M01"])
ck("M02 name zero; person not_found; grade forbidden; no restricted hits", obs["M02 name"]["matches"] == [] and obs["M02"]["person"] == "not_found" and obs["M02"]["event"] == "E-0001" and obs["M02"]["name_hit"] is False and obs["M02"]["grade"] == "forbidden" and obs["M02"]["restricted_files_hit"] is False and obs["M02"]["restricted_events_hit"] is False, obs["M02"])
ck("M03 default forbidden both; statuses rejected/expired/confirmed/confirmed; counts end 2/6", obs["M03 default"] == {"event": "forbidden", "link": "forbidden"} and obs["M03 propose_event"]["status"] == ["rejected", "expired", "confirmed", "confirmed"] and obs["M03 propose_event"]["event_link_counts"][-1] == [2, 5] and obs["M03 propose_link"]["event_link_counts"][-1] == [2, 6], obs["M03 propose_event"])
ck("M04 denied unchanged; expired/revoked denied unchanged", obs["M04"] == {"result": "denied", "unchanged": True} and all(obs[k]["result"] == "denied" and obs[k]["unchanged"] is True for k in ("X client expired", "X revoke people", "X revoke events")))
ck("M04 audit rows37 required true token/note/key/backup leak false", obs["M04 audit"]["rows"] == 37 and obs["M04 audit"]["required"] is True and obs["M04 audit"]["token_leak"] is False and obs["M04 audit"]["private_note"] is False and obs["M04 audit"]["key_leak"] is False and obs["M04 audit"]["backup_token"] is False, obs["M04 audit"])
ck("MCP stdio exit0 token not logged", obs["MCP stdio"] == {"exit": 0, "token_logged": False})

# ---- browser journey actual values ----
ck("flow A04-05 links actual40 planned45 bidirectional", flow["A04-05"] == {"links": ["F-0001", "G-0002", "P-0001"], "actual": 40, "planned": 45, "bidirectional": True}, flow["A04-05"])
for k in ("R-0001", "R-0002"):
    v = flow[k]
    ck("flow " + k + " stats 1/40/45 source1 fields stats hand answer", v["stats"] == [1, 40, 45] and v["source"] == 1 and v["fields"] == ["stats"] and v["hand"] is True and v["answer_visible"] is True, v)
    ck("flow " + k + " cancel0 confirm1", v["cancel_requests"] == 0 and v["confirmed_requests"] == 1)
ck("flow M04 added1 repeat0 readback errors0", flow["M04"]["added"] == 1 and flow["M04"]["repeat_added"] == 0 and flow["M04"]["read_back"] is True and flow["M04"]["errors"] == [])
ck("flow B03 preview 10-01 cancelled", flow["B03"] == {"previewed_date": "2026-10-01", "cancelled": True})
ck("flow B02 history readonly returned hand errors0", flow["B02 history"] == {"readonly": True, "returned": True, "hand": True, "errors": []})
ck("flow B05 note updated", flow["B05"]["edited_from_person"] is True and flow["B05"]["note_updated"] is True)

# ---- layout / keyboard / motion actual values ----
ck("ui 1440 all 11 overflow zero", set(ui["B06 1440"]["overflow"].values()) == {0}, ui["B06 1440"]["overflow"])
ck("ui 360 all 11 overflow zero", set(ui["B06 360"]["overflow"].values()) == {0}, ui["B06 360"]["overflow"])
ck("ui calendar 360 min39.42 stacked selected 9-30", ui["B06 calendar 360"]["min_cell_width"] == 39.421875 and ui["B06 calendar 360"]["stacked"] is True and ui["B06 calendar 360"]["selected"] == "2026-09-30")
ck("ui graph 360 labels66 overlap0 list33", ui["B06 graph 360"] == {"labels": 66, "overlap": 0, "list_items": 33}, ui["B06 graph 360"])
ck("ui motion normal shoot delays [1.5s,5.5s,7.5s]", [x[0] for x in ui["B06 motion"]["normal"]] == ["shoot", "shoot", "shoot"] and [x[2] for x in ui["B06 motion"]["normal"]] == ["1.5s", "5.5s", "7.5s"], ui["B06 motion"]["normal"])
ck("ui motion system/app animation none", all(x[0] == "none" for x in ui["B06 motion"]["system"] + ui["B06 motion"]["app"]))
ck("ui keyboard focus/escape/return/save1/material picker", all(ui["B06 keyboard"][k] is True for k in ("focus_inside", "escape", "returned", "material_picker")) and ui["B06 keyboard"]["saved"] == 1, ui["B06 keyboard"])
ck("ui errors []", ui["errors"]["errors"] == [])
ck("ui X remote delete dialogs1 modal0 deletedfalse", ui["X remote delete"] == {"dialogs": 1, "modal": 0, "deleted": False})
ck("ui X search exact keyboard", ui["X search"] == {"exact": True, "keyboard": True})
ck("ui C02 R-0001 actions include review AI & detail link", "预览 AI 请求" in ui["C02 R-0001"]["actions"] and "看记录详情 →" in ui["C02 R-0001"]["actions"] and ui["C02 R-0001"]["ai_shown"] is True and ui["C02 R-0001"]["review_shown"] is True)

# ---- real Windows Credential Manager adapter (t6 new evidence) ----
for k in ("adapter_ok", "after_write_same_process_match", "after_write_cross_process_match", "credential_blob_nonempty", "replace_ok", "replace_cross_process_match", "clear_ok", "cleanup_no_residue", "cloud_password_set", "cloud_db_is_ref_not_plaintext", "cloud_secret_roundtrip", "cloud_secret_cross_process", "cloud_replace_ok", "cloud_clear_no_secret", "ai_db_is_ref_not_plaintext", "ai_secret_roundtrip", "ai_secret_cross_process", "ai_clear_no_secret", "all_own_targets_no_residue"):
    ck("vault " + k, vault.get(k) is True, vault.get(k))
ck("vault statuses 200", all(vault.get(k) == 200 for k in ("cloud_save_status", "cloud_replace_status", "cloud_clear_status", "ai_save_status", "ai_clear_status")), {k: vault.get(k) for k in ("cloud_save_status", "cloud_replace_status", "cloud_clear_status", "ai_save_status", "ai_clear_status")})

failed = [r for r in rows if not r[1]]
summary = {"total": len(rows), "passed": len(rows) - len(failed), "failed": failed}
(QA / "results-check" / "review_assertions.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(summary["total"], ensure_ascii=False), "checks;", "FAILED:" if failed else "ALL PASS")
if failed:
    for x in failed:
        print("FAIL", x)
    sys.exit(1)
