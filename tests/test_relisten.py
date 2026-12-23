import json
import threading
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path

from stt_eval import relisten, score

EXAMPLE = Path(__file__).parent.parent / "examples" / "lines.tsv"


def items():
    return relisten.disputed(score.read_lines(EXAMPLE), "live", "rehear")


def test_only_lines_that_differ_in_words_and_not_unclear():
    # 1 agrees; 8 is "-" (can't be made out)
    assert sorted(x["id"] for x in items()) == ["2", "3", "4", "5", "6", "7"]


def test_order_is_mixed_and_fixed():
    firsts = {x["first"] for x in items()}
    assert firsts == {"live", "rehear"}  # both systems show up as A somewhere
    assert [x["id"] for x in items()] == [x["id"] for x in items()]


def test_plain_hides_punctuation_style():
    assert relisten.plain("Po, po.") == relisten.plain("po po")


def test_answer_maps_a_b_back_to_the_system():
    x = items()[0]
    assert relisten.answer(x, "a")["pick"] == x["first"]
    assert relisten.answer(x, "b")["pick"] == x["second"]
    assert relisten.answer(x, "unclear")["said"] == ""
    assert relisten.answer(x, "typed", "  po   po ")["said"] == "po po"


def test_relabel_replaces_the_reference():
    rows = score.read_lines(EXAMPLE)
    answers = {"5": {"pick": "rehear", "said": "Po, po."}, "3": {"pick": "unclear", "said": ""}}
    new = {r["id"]: r for r in relisten.relabel(rows, answers)}
    assert new["5"]["said"] == "Po, po."
    assert new["3"]["said"] == "-"


def test_page_never_sends_system_names(tmp_path):
    clips = tmp_path / "clips"
    clips.mkdir()
    with wave.open(str(clips / "2.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 800)
    answers = tmp_path / "answers.tsv"
    server = ThreadingHTTPServer(("127.0.0.1", 0), relisten.make_handler(items(), clips, answers))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        body = urllib.request.urlopen(base + "items").read().decode()
        assert "live" not in body and "rehear" not in body
        assert urllib.request.urlopen(base + "clips/2").status == 200
        req = urllib.request.Request(base + "save", json.dumps({"id": "2", "choice": "a"}).encode(),
                                     {"Content-Type": "application/json"})
        urllib.request.urlopen(req)
        assert relisten.read_answers(answers)["2"]["pick"] in ("live", "rehear")
    finally:
        server.shutdown()
