# ReplayAI

Search basketball footage in English and replay a short window around each hit. Run on a laptop with a browser, FFmpeg and CPU inference. No hosted model or API key required.

**Try it** · Click **Try the sample drill**, search for **Morgan layup**, then click the top result. The player starts at 0:24, four seconds before the indexed play. Search for **corner three** and switch between periods to see two different shooters.

## Run locally

Use Python 3.11 or 3.12 and FFmpeg with ffprobe and libx264. On macOS with Homebrew:

```sh
brew install ffmpeg python@3.12
git clone https://github.com/MingheFu/ReplayAI.git
cd ReplayAI
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python engine.py
python -m uvicorn app:app
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). The setup command downloads and verifies about 150 MB of [quantized CLIP weights and tokenizer](https://huggingface.co/Xenova/clip-vit-base-patch32) under .cache/models. Subsequent launches only need the activated environment and uvicorn command. The 48-second sample is generated locally with Pillow and FFmpeg.

Use one server worker on loopback with trusted files. This personal prototype has no authentication, upload quota or persistent job queue. Each import keeps a video copy, thumbnails and an index under .cache/library. Stop the server before removing a film directory. Completed indexes survive restarts. Interrupted imports need to be repeated.

## Import a game

Choose **Import film** and a browser-playable H.264 MP4 up to four hours long. Start with a short excerpt. Use footage you have permission to process. The optional UTF-8 CSV uses elapsed video seconds, starting at zero.

```csv
seconds,period,description
4,1,Morgan corner three
12,1,Ellis free throw
```

If your play log uses a countdown clock, prepare two files:

- anchors.csv with header `period,clock,seconds` and manually observed rows such as `1,11:45,20` and `1,11:35,30`.
- plays.csv with header `period,clock,description` and rows such as `1,11:40,Morgan corner three`.

Run `python align.py anchors.csv plays.csv > events.csv` and import events.csv. This example maps the shot to 25 seconds. Add anchors around timeouts and cuts. Linear interpolation within each period skips unbracketed plays and gaps over 90 video seconds. Repeated clock readings use the first exact match. Review ambiguous stoppages manually.

## How ranking works

1. FFmpeg samples every two seconds by default. A single background worker embeds batches of four frames with CLIP ViT-B/32 via ONNX Runtime. Normalized 512-dimensional vectors are stored in NumPy format.
2. Visual search scores sampled frames by cosine similarity. Event search attaches descriptions to the nearest sample and scores words with BM25. Selecting a period restricts candidates to samples with matching event annotations in every mode.
3. Hybrid search sums weighted reciprocal ranks, using zero-based rank and a denominator of 20 + rank. Visual weight is 1 and positive lexical matches receive 1.4. These heuristics favor named plays without comparing raw score scales.
4. Suppress hits within five seconds of a higher-ranked hit. Show up to eight clips with raw scores, thumbnails and a four-second window on each side. An empty query browses chronologically.

Frame similarity can miss motion, small details and off-center players. Visual results always have a nearest neighbor, even for irrelevant queries. Player names and game context work best with annotations. V1 includes no player tracking, automatic scoreboard OCR, broadcast download or NBA data feed.

## Reproduce the checks

Run `python -m unittest` for model-free tests. After indexing the sample, run `python evaluate.py` with the same model directory. Reference run on the eight single-target questions in questions.csv:

| Mode | Hit@1 | Hit@3 | MRR@8 |
|---|---:|---:|---:|
| Visual | 0.500 | 0.875 | 0.671 |
| Events | 1.000 | 1.000 | 1.000 |
| Hybrid | 1.000 | 1.000 | 1.000 |

A hit requires the center timestamp to fall within two seconds of the target. Missing targets contribute zero reciprocal rank. This is a synthetic smoke test with six plays, visible labels, high query overlap and two period-filtered questions. Event search already saturates it. These numbers provide no evidence of hybrid gains or accuracy on broadcasts. For a separate evaluation, use `python evaluate.py FILM_ID my_questions.csv` with an ID from [the local library API](http://127.0.0.1:8000/films) and columns `query,target,period`. Leave period blank for unrestricted searches.

Optional browser smoke test with the server running and an empty library or sample already indexed:

```sh
python -m pip install playwright
python -m playwright install chromium
python demo.py
python smoke.py
```

This generates drill.mp4 and drill.csv in the working directory and imports an additional film. The browser needs H.264 support.
