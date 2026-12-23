"""Blind re-listen: where two systems disagree, which one wrote what was said?

    stt-relisten serve lines.tsv --audio clips/ --a live --b rehear     # a local page, answers.tsv
    stt-relisten relabel lines.tsv answers.tsv -o relabelled.tsv         # then stt-score relabelled.tsv

Reference lines typed while the speech-to-text output is in view lean towards it, so a
system that disagrees with it is scored down for the labeller's bias. Here every line
where the two systems differ in words is shown as A and B, in a fixed random order, with
no system names, no old reference and no punctuation (systems punctuate differently,
which would give them away). Every disputed line, not only those where the new system
lost: re-checking only those could help it and never hurt it.

The clip of line `id` is `<audio dir>/<id>.wav` (or the file named in an `audio` column).
An optional `context` column (say, the agent's line before) is shown above the choices.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from stt_eval import text
from stt_eval.score import read_lines, write_lines

COLUMNS = ["id", "pick", "said", "at"]  # pick: a system's column name | typed | unclear


def plain(line: str) -> str:
    """Lowercase, no punctuation: what the listener sees for both systems."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w'\u2019 ]", " ", line.lower())).strip()


def disputed(rows: list[dict], a: str, b: str) -> list[dict]:
    """Lines where the systems differ in words, each with its hidden A/B order."""
    out = []
    for r in rows:
        if r["said"].strip() == "-" or text.words(r[a]) == text.words(r[b]):
            continue
        a_first = hashlib.sha1(r["id"].encode()).digest()[0] % 2 == 0
        first, second = (a, b) if a_first else (b, a)
        out.append({"id": r["id"], "context": r.get("context", ""), "first": first, "second": second,
                    "texts": {a: r[a], b: r[b]}, "audio": r.get("audio", "")})
    out.sort(key=lambda x: hashlib.sha1(("order" + x["id"]).encode()).hexdigest())
    return out


def read_answers(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f, delimiter="\t")}


def write_answers(path: Path, answers: dict[str, dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, delimiter="\t")
        w.writeheader()
        w.writerows(answers.values())


def answer(item: dict, choice: str, typed: str = "") -> dict:
    """Turn a page choice (a / b / typed / unclear) into a saved row; the page never sees system names."""
    if choice in ("a", "b"):
        pick = item["first"] if choice == "a" else item["second"]
        said = item["texts"][pick]
    elif choice == "typed":
        pick, said = "typed", re.sub(r"\s+", " ", typed).strip()
    elif choice == "unclear":
        pick, said = "unclear", ""
    else:
        raise ValueError(choice)
    return {"id": item["id"], "pick": pick, "said": said, "at": datetime.now().isoformat(timespec="seconds")}


def relabel(rows: list[dict], answers: dict[str, dict]) -> list[dict]:
    """The reference replaced by the re-listened line; can't-tell lines become `-` (left out)."""
    out = []
    for r in rows:
        a = answers.get(r["id"])
        if a:
            r = {**r, "said": "-" if a["pick"] == "unclear" else a["said"]}
        out.append(r)
    return out


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Blind re-listen</title><style>
body{font:17px system-ui;max-width:760px;margin:30px auto;padding:0 16px;color:#222}
.ctx{color:#666;font-size:15px;margin:14px 0}.opt{display:block;width:100%;text-align:left;font-size:19px;
padding:12px 14px;margin:8px 0;border:2px solid #ccc;border-radius:8px;background:#fff;cursor:pointer}
.opt:hover,.opt.on{border-color:#36c}.opt.on{background:#eef3ff}
input{width:100%;font-size:18px;padding:8px;box-sizing:border-box}.row{display:flex;gap:8px;margin-top:10px}
.row button{font-size:15px;padding:8px 12px}#status{color:#666;margin-top:10px}
</style></head><body>
<div id="pos"></div><audio id="audio" controls autoplay style="width:100%;margin-top:8px"></audio>
<div class="ctx">Before: <i id="ctx"></i></div>
<p>Which one is what was said? Spelling of ë/ç does not matter.</p>
<button class="opt" id="a"></button><button class="opt" id="b"></button>
<div class="row"><input id="typed" placeholder="Neither: type what was said, then Enter"></div>
<div class="row"><button id="prev">← back</button><button id="unclear">can't tell (4)</button>
<button id="replay">replay (Esc)</button></div><div id="status"></div>
<script>
const $=id=>document.getElementById(id);let items=[],pos=0;
async function load(){items=await (await fetch("items")).json();pos=Math.max(0,items.findIndex(x=>!x.done));show()}
function show(){const x=items[pos];if(!x){$("pos").textContent="Nothing to re-listen: the systems agree.";return}
 $("pos").textContent=`Line ${pos+1} of ${items.length} · ${items.filter(x=>x.done).length} answered`;
 $("audio").src="clips/"+encodeURIComponent(x.id);$("ctx").textContent=x.context||"(none)";
 $("a").textContent="A (1): "+x.a;$("b").textContent="B (2): "+x.b;
 $("a").className="opt"+(x.done==="a"?" on":"");$("b").className="opt"+(x.done==="b"?" on":"");
 $("typed").value=x.typed||"";$("status").textContent=x.done?"answered: "+x.done:""}
async function save(choice,typed=""){const x=items[pos];
 const res=await fetch("save",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:x.id,choice,typed})});
 if(!res.ok){$("status").textContent="not saved: "+await res.text();return}
 x.done=choice;x.typed=typed;if(pos<items.length-1){pos++;show()}else{show();$("status").textContent="All done: run relabel."}}
$("a").onclick=()=>save("a");$("b").onclick=()=>save("b");$("unclear").onclick=()=>save("unclear");
$("prev").onclick=()=>{pos=Math.max(pos-1,0);show()};$("replay").onclick=()=>{$("audio").currentTime=0;$("audio").play()};
$("typed").addEventListener("keydown",e=>{if(e.key==="Enter"&&$("typed").value.trim())save("typed",$("typed").value.trim())});
document.addEventListener("keydown",e=>{if(e.target.tagName==="INPUT")return;
 if(e.key==="1")save("a");else if(e.key==="2")save("b");else if(e.key==="4")save("unclear");else if(e.key==="Escape")$("replay").click()});
load();
</script></body></html>"""


def make_handler(items: list[dict], audio_dir: Path, answers_path: Path):
    by_id = {x["id"]: x for x in items}
    lock = threading.Lock()

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def reply(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/":
                self.reply(200, PAGE.encode(), "text/html; charset=utf-8")
            elif self.path == "/items":
                done = read_answers(answers_path)
                page = []
                for x in items:  # A/B texts only: never which system is which
                    a = done.get(x["id"])
                    choice = typed = ""
                    if a:
                        choice = a["pick"] if a["pick"] in ("typed", "unclear") else \
                            ("a" if a["pick"] == x["first"] else "b")
                        typed = a["said"] if a["pick"] == "typed" else ""
                    page.append({"id": x["id"], "context": x["context"], "a": plain(x["texts"][x["first"]]),
                                 "b": plain(x["texts"][x["second"]]), "done": choice, "typed": typed})
                self.reply(200, json.dumps(page, ensure_ascii=False).encode(), "application/json")
            elif self.path.startswith("/clips/"):
                x = by_id.get(unquote(self.path[len("/clips/"):]))
                # Only clips of disputed lines: the id picks the file, never a path from the request.
                path = audio_dir / (x["audio"] or f"{x['id']}.wav") if x else None
                if path is None or not path.is_file():
                    self.reply(404, b"no such clip", "text/plain")
                else:
                    self.reply(200, path.read_bytes(), "audio/wav")
            else:
                self.reply(404, b"", "text/plain")

        def do_POST(self) -> None:
            got = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            x = by_id.get(got.get("id"))
            if self.path != "/save" or x is None or got.get("choice") not in ("a", "b", "typed", "unclear"):
                self.reply(400, b"bad answer", "text/plain")
                return
            with lock:
                done = read_answers(answers_path)
                done[x["id"]] = answer(x, got["choice"], str(got.get("typed", "")))
                write_answers(answers_path, done)
            self.reply(200, b"ok", "text/plain")

    return Page


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    s = sub.add_parser("serve", help="the A/B page on localhost")
    s.add_argument("lines", type=Path)
    s.add_argument("--audio", type=Path, required=True, help="folder of <id>.wav clips")
    s.add_argument("--a", required=True, help="first system column")
    s.add_argument("--b", required=True, help="second system column")
    s.add_argument("--answers", type=Path, default=Path("answers.tsv"))
    s.add_argument("--port", type=int, default=8766)
    r = sub.add_parser("relabel", help="write the lines with the re-listened references")
    r.add_argument("lines", type=Path)
    r.add_argument("answers", type=Path)
    r.add_argument("-o", "--out", type=Path, required=True)
    a = ap.parse_args(argv)
    rows = read_lines(a.lines)
    if a.command == "relabel":
        write_lines(a.out, relabel(rows, read_answers(a.answers)))
        print(f"wrote {a.out}: now run stt-score on it")
        return
    items = disputed(rows, a.a, a.b)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(items, a.audio, a.answers))
    url = f"http://127.0.0.1:{a.port}/"
    print(f"{len(items)} disputed lines at {url}, answers saved to {a.answers} (Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
