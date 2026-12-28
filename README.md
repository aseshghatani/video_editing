# Horror Story Video Template

A reusable, deterministic template for a serialized Hinglish horror-story channel. It recreates the accepted EP01 2D cut-out night style, hard-cut pacing, Hinglish karaoke captions, dark-ambient sound bed and serialized count/rule storytelling in **1920x1080 landscape at 30 fps**.

This folder is self-contained. Nothing outside `horror-template/` is read or modified by the build.

## Output format

- **Orientation:** 1920x1080 landscape, 16:9, 30 fps (confirmed for this channel template).
- **Recomposition:** layouts are recomposed for 16:9. Visuals are never stretched or cropped from the old 9:16 drawings.
- **Length:** normal episodes follow the voiceover duration. The accepted 35-second EP01 hook remains a marked legacy exception (`timing.mode = legacy_explicit_timeline`).
- **Captions:** exact script wording. Timing defaults to fast deterministic FFmpeg speech/silence detection with weighted script alignment; optional `--stable-ts` enables Whisper-based ASR alignment for review.
- **Audio:** AAC 48 kHz stereo, loudness normalized to `I=-15:TP=-0.6:LRA=9`.
- **Video:** H.264 `yuv420p`, faststart. NVENC is used only after a live probe succeeds; otherwise libx264 is used.

## Install

Requirements: Python 3.12 with Pillow, FFmpeg and FFprobe on `PATH`, Windows PowerShell (the bundled command wrappers are `.cmd` files).

Run the CLI with **system Python** (`python -m src.cli ...`, or the `bin\*.cmd` wrappers). Install Pillow for that Python (`python -m pip install pillow`). The default `ffmpeg_silence` caption path needs no virtual environment, GPU, model weights or network access.

The optional `--stable-ts` caption path uses a local `.venv/` and `.models/` directory. Both are Git-ignored and are not included in the repository. Pinned packages are in `requirements.txt`:

- `torch==2.11.0+cu128` (CUDA 12.8; RTX 3050 Ti detected and verified)
- `torchaudio==2.11.0+cu128`
- `stable-ts==2.19.1`
- `openai-whisper==20250625`

To recreate the optional environment locally, run these commands from the `horror-template/` folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The optional alignment worker downloads the Whisper `small` model on first use to `.models/whisper/small.pt` (also Git-ignored). If CUDA memory is tight, it automatically tries `base` on CUDA and then `small`/`base` on CPU.

## GitHub notes

The repository tracks source code, the base scaffold, fonts, series canon, reference images, approved storyboards and read-only `raw/` inputs. `.gitignore` keeps local environments, model weights, benchmark copies, temporary test series, caches and generated audio/video out of Git. Rendered outputs remain local, versioned and ignored.

## Quick start

Run from `horror-template/` (or add `bin\` to `PATH` for this PowerShell session):

```powershell
$env:Path = "$PWD\bin;$env:Path"

# 1. Create a series and first episode (raw/ is never created or edited by the build)
new-series my-series --title "My Series"
new-episode my-series ep01

# 2. Place read-only inputs here
#    series/my-series/raw/ep01.txt   (narration script)
#    series/my-series/raw/ep01.mp3   (voiceover)

# 3. Draft the storyboard and caption timing
make-video my-series ep01 --redraft

# Optional ASR alignment instead of the simple default:
# make-video my-series ep01 --redraft --stable-ts

# 4. Review the draft, character list and any new visuals needing code
#    Then approve the storyboard
approve-storyboard my-series ep01

# 5. Fast contact-sheet preview (one frame per shot)
make-video my-series ep01 --preview

# 6. Full render (never overwrites an existing output)
make-video my-series ep01

# 7. Only after you approve the finished episode, update canon and character statuses
approve-episode my-series ep01 output
```

For EP01 of `dhundh-ki-pukaar`, the accepted 35-second hook storyboard is already approved under `series/dhundh-ki-pukaar/episodes/ep01/storyboard.json`.

## Approvals and safe workflow

1. **Orientation is already confirmed at 1920x1080 landscape.** Changing orientation requires explicit user approval and recomposed layouts.
2. `make-video` checks both `raw/<episode>.txt` and `raw/<episode>.mp3` and stops with a clear error if either is missing. `raw/` is read-only.
3. Before layout work, `make-video` lists characters found in the script. New or unapproved characters block the storyboard until approved in `characters.json` and given approved reference images.
4. `make-video` drafts `episodes/<episode>/storyboard.draft.json` and `.md` with shot timing derived automatically from the voiceover and script, exact script caption wording, and any `new_visuals_needed`.
5. Show the character images and storyboard and wait for user approval. `approve-storyboard` promotes the draft to `storyboard.json`.
6. Show sample frames (3 by default for EP01) and wait for approval before a full episode render or pilot.
7. Finished videos are versioned: `output.mp4`, then `output-v2.mp4`, `output-v3.mp4`, etc.
8. After the user approves an episode, run `approve-episode` to append to `story-so-far.md` and update character status.

## What `make-video` does

1. **Preflight:** validates raw inputs, exact script/caption wording, character approvals, approved storyboard, orientation and unsupported visuals.
2. **Audio build:** mixes the voiceover with the synthesized dark drone/wind bed, object SFX cues and voice-priority ducking, then runs loudness normalization. Normal episodes keep voice tempo at 1.0 and follow the full VO duration; EP01 legacy uses the accepted 35-second explicit timeline (1.07x pitch-preserving VO retime).
3. **Caption timing:** the default is deterministic FFmpeg speech/silence detection plus weighted script alignment (`ffmpeg_silence`): fast, local and model-free. Captions always keep the script's exact wording. Optional `--stable-ts` runs the `.venv` worker with Whisper `small` on CUDA (automatic fallback to `base`/CPU), passes a trimmed script-vocabulary prompt, uses phonetic/global alignment, caches raw/meta results under `episodes/<episode>/generated/`, and reports `unheard_words` and `low_confidence_words`. If a prompted run aligns poorly (below 85% or leaves an ASR gap over 10s), the worker retries without the prompt and keeps the better result. `--force-timing` invalidates the caption-timing cache. Simple timing is the default and preferred unless ASR review is explicitly needed.
4. **Storyboard layout:** reusable scene components are selected from `storyboard.json`; normal episodes are grouped into shots of at most ~3 seconds by default (a long single caption phrase may run longer), and unsupported visuals are listed in `new_visuals_needed` rather than drawn as placeholders.
5. **Parallel rendering:** each shot renders in an isolated Python subprocess (`src/render_worker.py`). Up to 4 workers run concurrently. Static scene backgrounds are cached as PNG layers keyed by scene/style/font hashes; each shot is cached as an encoded MP4 segment keyed by storyboard/style/encoder/code hashes so interrupted renders resume and unchanged shots are reused.
6. **Final encode:** shot segments are concatenated with stream copy and muxed with the mastered audio, so drawing runs in parallel while H.264 encoding happens inline per worker.
7. **QA and logging:** writes a 16-frame contact sheet, probes resolution/fps/frame count/durations/audio stream/sample rate/decode validity, and appends a row to `logs/renders.csv` with stage timings, settings, encoder, file size and status.

### Encoder selection

`style.json` uses `render.encoder.prefer = "auto"`: FFmpeg probes `h264_nvenc`; if it passes, GPU settings `p5 / tune hq / vbr / cq 19` are used, otherwise the deterministic `libx264 / medium / crf 18` fallback is used. The real-frame comparison is saved in `logs/encoder_benchmark.json`.

Measured on 90 real 1920x1080 frames (3.0 s) from EP01 scenes:

| Setting | Encode speed | Size | Bitrate | Decode | SSIM (vs raw) |
|---|---:|---:|---:|---|---:|
| NVENC P5 CQ19 | 121.6 fps (0.74 s) | 6.33 MB | 16.9 Mbps | OK | 0.98165 |
| NVENC P4 CQ18 | 153.3 fps (0.59 s) | 6.55 MB | 17.5 Mbps | OK | 0.98192 |
| libx264 medium CRF18 | 35.9 fps (2.51 s) | 4.16 MB | 11.1 Mbps | OK | 0.97960 |

NVENC is 3.4–4.3x faster at larger file sizes for this grainy dark style. Drawing is the main render bottleneck (~2.5–3 fps per worker), so both encoders are faster than drawing; libx264 remains the automatic fallback whenever NVENC is unavailable or fails its probe.

### Measured rebuilds

| Output | Length | Encoder | Total wall | File size | QA |
|---|---:|---|---:|---:|---|
| Baseline accepted EP01 (not rerun) | 35.0 s | original | 374.7 s | 45.1 MB | accepted |
| EP01 rebuild `output.mp4` | 35.0 s | NVENC | 185.2 s | 74.5 MB | PASS |
| EP01 rebuild `output-v2.mp4` | 35.0 s | libx264 | 158.8 s | 45.5 MB | PASS |
| Temp test pilot (development only; removed before GitHub packaging) | 60.0 s | NVENC | 316.8 s | 124.6 MB | PASS |

The libx264 EP01 rebuild ran second and reused warm static-layer caches, while the NVENC rebuild paid cold-cache layer generation; drawing dominates ~95% of wall time. The isolated frame benchmark is the cleaner encoder comparison. A 7-minute (420 s) episode is estimated at **~37 minutes** on this machine using the observed 5.28 s per video second (both EP01 NVENC and the 60 s pilot), or **~32 minutes** if the warm-cache libx264 EP01 ratio (4.54 s/s) holds.

## Folder map

```text
horror-template/
  .gitignore                  excludes local environments, models, caches, test series and generated media
  AGENTS.md                   hard rules, style contract and build workflow
  README.md                   this file
  PROGRESS.md                 current status, measurements and approvals
  requirements.txt            pinned .venv packages
  bin/                        new-series, new-episode, make-video, approve-* wrappers
  src/                        shared video-building code
    cli.py                    commands
    pipeline.py               audio, parallel segment render, cache, mux, QA, logs
    render_worker.py          isolated per-shot worker process
    render_core.py            audio mix, camera, grade, flicker, grain, captions, fades
    timing.py                 simple default caption timing + optional stable-ts + cache
    asr_worker.py             .venv stable-ts worker (CUDA small -> CUDA base -> CPU)
    storyboard.py             draft/approve/validate storyboards
    components/               reusable scenes, portraits, overlays, captions, common art
    legacy_ep01.py            exact accepted 35s EP01 timeline/captions/audio cues
  templates/base/             clean series scaffold copied by new-series
  scripts/encoder_benchmark.py real-frame NVENC/libx264 comparison
  logs/renders.csv            append-only render timing log
  logs/encoder_benchmark.json NVENC/libx264 benchmark results
  .models/whisper/            local-only, ignored (optional stable-ts model weights)
  .venv/                      local-only, ignored (optional stable-ts environment)
  series/<series>/
    style.json                fonts, colours, captions, effects, audio levels, render settings
    fonts/                    bundled fonts
    shared/                   music, SFX, overlays (synthesized in code for EP01 style)
    characters.md             human-readable character bible
    characters.json           machine-readable cast registry
    characters/<name>/        approved reference images + hashes
    locations.md              reusable sets and props
    story-so-far.md           approved episode summaries and open mysteries
    raw/                      ep01.txt, ep01.mp3, etc. (READ ONLY)
    episodes/<episode>/
      storyboard.draft.json   generated draft awaiting approval
      storyboard.json         approved, editable shot plan
      assets/                 episode-specific source assets
      generated/              local-only, ignored (caches, timing, audio, video, QA, samples)
```

## Current status and limitations

See `PROGRESS.md` for live status, measurements and outstanding approvals.

- Reusable components currently cover the approved EP01 sets/props: bungalow exterior, character portraits, four figures, four beds, doorway slippers, verandah bell, five cups and single cup. New locations/props must be coded and listed in `new_visuals_needed`.
- Only the four approved EP01 household portraits have full art. `naam-chor` is approved as silhouette/pale eyes only. Ama Doma and Ramesh remain unrendered/unapproved visually.
- WhisperX is not installed and was not compared; installing it requires separate approval. Simple FFmpeg speech-interval timing is the default; `stable-ts` is optional via `--stable-ts`, and no further stable-ts work is planned unless requested.
- Optional `stable-ts` alignment uses a script-vocabulary prompt, global sequence alignment, a Devanagari/Latin phonetic matcher and grouped matching for ASR words that merge two script words. Script words with no confident ASR match stay in captions and are flagged in `unheard_words`; weak matches are recorded in `low_confidence_words`. Review flagged items when exact spoken-vs-omitted status matters.
- Novel script beats that do not match the eight reusable EP01 scene components are reported in `new_visuals_needed` and require coding before rendering. Storyboard visual inference is heuristic; review and edit `storyboard.draft.json` before approval.
- Development-only test series (`zz-pilot-test`, `zz-pipeline-test`), `_benchmarks/`, `.tmp/`, `.venv/` and `.models/` were removed during GitHub packaging. Historical measurements remain in `PROGRESS.md`; generated outputs such as `output-v2.mp4` stay local and ignored.
