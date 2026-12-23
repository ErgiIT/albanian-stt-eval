# albanian-stt-eval

How I measure speech-to-text on real Albanian phone calls, taken out of the voice agent I
build and run ([agent-refusal-guard](https://github.com/ErgiIT/agent-refusal-guard) is
another piece of it). Two tools:

- `stt-score`: word error rate for Albanian, plus the errors that matter on a phone line
  (a "jo" / "nuk" / "s'" heard that was not said, po↔jo swaps, wrong numbers), and a
  line-by-line comparison of two systems with a sign test;
- `stt-relisten`: a blind A/B page for re-checking the reference lines where two systems
  disagree, because the first labels can be biased towards one of them.

This repo is only the measuring part: no call audio, transcripts or labels from real calls.
The lines in `examples/` are made up.

## The result it measured

Speech-to-text is the weakest part of an Albanian voice agent. I typed what callers really
said on 120 lines from 28 real calls, then tried to fix the transcripts after the fact.

- **From text alone, it doesn't work.** An LLM (Claude Haiku 4.5, Sonnet 5.5) given the
  call so far and the heard line either changed nothing or broke right lines. The misheard
  lines still read as normal Albanian, so the error can only be heard, not read.
- **Letting an audio model listen again does.** Gemini 3.8 Flash got the clip, the line the
  live speech-to-text heard, and the call so far, and wrote what the caller said. The prompt
  was tuned on 14 calls; the other 14 (67 lines) were scored once.

| 67 held-out lines | Live speech-to-text | Gemini re-hearing | Lines fixed / broken | Sign test |
| --- | --- | --- | --- | --- |
| First labels | 19.8% | 18.7% | 13 / 9 | p = 0.52 |
| Blind re-listened labels | 21.5% | **14.5%** | **18 / 5** | **p = 0.01** |

It takes about 4.4 s per line, so it runs after the call (transcripts, lead review), not live.

## Why the labels had to be re-checked

I typed the first references while the live transcript was on screen. On the 49 lines where
the two systems disagreed, `stt-relisten` showed both versions as A and B, in a fixed random
order, without names, without my old label and without punctuation (the two systems
punctuate differently, which would give them away). I picked the re-hearing's version 33
times, the live one 7 times, typed my own 8 times and could not tell once. Half of the
disputed labels changed: they had leaned towards the transcript I could see.

Every disputed line goes on the page, not only the ones where the new system lost:
re-checking only those could help it and never hurt it. One listener (me) is still a
limit; a second one on the same page is the next check.

## How the scoring works

- Words are compared lowercase, without punctuation, with ë/ç folded to e/c: a reference
  typed on a phone without ë is not a speech-to-text error.
- Lines marked `-` (can't be made out) are left out for every system.
- Calls are split whole into `dev` and `test` (by a hash of the call, or a `split` column):
  lines of the same call share a voice and a line, so they are not independent.
- "Short" lines (≤ 3 words) get their own WER: "Po.", "Jo, faleminderit." carry the
  decisions and hide inside an average of long lines.
- The sign test counts lines, not words, and leaves out ties.

## What's here

```
src/stt_eval/
  text.py       words(), edit_distance(), negation / yes-no / number checks for Albanian
  score.py      stt-score: WER per split, short-line WER, flips, better/worse, sign test
  relisten.py   stt-relisten: the blind A/B page, and relabel to write the new references
examples/
  lines.tsv     8 made-up lines: id, group (call), split, said, then one column per system
tests/          pytest: the text rules, the scores on the examples, the page never leaking names
```

## Run it

Python 3.11+, no dependencies.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check .

stt-score examples/lines.tsv --baseline live --system rehear

# with your own clips: <audio dir>/<id>.wav for each line
stt-relisten serve lines.tsv --audio clips/ --a live --b rehear   # answers.tsv
stt-relisten relabel lines.tsv answers.tsv -o relabelled.tsv
stt-score relabelled.tsv --baseline live --system rehear
```

## License

MIT, Ergi Aliko.
