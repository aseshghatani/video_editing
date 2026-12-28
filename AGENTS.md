# AGENTS.md — Horror Story Video Template

This folder is a self-contained reusable template for a serialized Hinglish horror-story channel. Read this file, `PROGRESS.md`, `README.md`, and the selected series' files before changing or rendering anything. Simple FFmpeg speech-interval caption timing is the default; stable-ts is optional via `--stable-ts` and should not be expanded unless the user asks.

## Hard boundaries

1. **Work only inside `horror-template/`.** Never edit, move or delete files outside this folder, especially the accepted `Export/` project and `RAW/` inputs.
2. **Do not modify `raw/`.** Scripts and voiceovers in `series/<series>/raw/` are read-only inputs. Build outputs belong under `episodes/<episode>/generated/`.
3. **Never overwrite a finished video.** Allocate `output.mp4`, then `output-v2.mp4`, `output-v3.mp4`, etc.
4. **Ask before installing packages or downloading new model weights.** `stable-ts`, PyTorch CUDA and the Whisper `small` model were explicitly approved and are pinned in `requirements.txt`; do not add packages (including WhisperX) without approval.
5. **Ask before changing character looks.** New characters, costume changes, colour changes or replacement reference images require approval.
6. **Show character images and storyboards and wait for approval.** Draft storyboards live at `episodes/<episode>/storyboard.draft.json`; only an approved `storyboard.json` may be rendered.
7. **Show 3 sample frames and wait for approval before any full episode render or pilot.** Do not start a full render or pilot until the user approves the sample frames.
8. **Every finished episode is versioned.** After episode approval, update `story-so-far.md` and the affected character status with `approve-episode`.
9. **Never retry or work around a sandbox denial.** If the sandbox denies a command, stop immediately. Give the user the exact PowerShell command, the folder to run it in, what it does, and what success looks like, then wait for the user to paste the output. Do not rerun the command, redirect paths to bypass the denial, or attempt another route.
10. **Keep Git history clean.** Track source, scaffold, style/canon docs, fonts, reference art, approved storyboards and read-only `raw/` inputs. Never commit `.venv/`, `.models/`, `.tmp/`, `_benchmarks/`, `series/zz-*`, caches or generated audio/video. Finished `output*.mp4` files remain local and ignored.

## Confirmed format and non-negotiable visual style

- **1920x1080 landscape, 16:9, 30 fps** is confirmed for this channel template. Recompose every layout for 16:9; never stretch or crop the old 9:16 drawings. Changing orientation requires explicit user approval before layout work.
- Normal episodes are 5–7 minutes and follow the voiceover length. The accepted 35-second EP01 hook is the sole legacy exception (`timing.mode = legacy_explicit_timeline`).
- Flat 2D cut-out/vector characters with thick near-black outlines and restrained facial acting.
- Stage-like centred compositions, large negative space, prop-led storytelling and hard cuts.
- Palette anchors: void `#070606`, night `#090B13`, deep `#0E1625`, indigo `#111629`, amber `#E2A23D`, tea red `#D83A32`, bone `#CFCCC4`, white `#F7F4EE`.
- Cold indigo/blue night + warm amber practical light; crimson only for counts, anomalies and danger.
- No glossy 3D, painterly AI plates, gore, infographic leader lines, dense HUDs or shaky-camera chaos.
- Hinglish caption chunks: heavy white type with black stroke and shadow; amber for key nouns/counts; crimson for danger/taboo reveals. Word-by-word rise and alpha reveal, recentering as words land, hard-swapping chunks.
- Audio: dialogue-first, low dark-ambient drone and wind, sparse original object SFX, silence pockets before reveals. No forced EDM beat grid.

## Series layout

```text
horror-template/
  .gitignore                   excludes local environments, models, caches, test series, generated media and renders
  AGENTS.md
  README.md
  PROGRESS.md
  requirements.txt             pinned .venv packages
  bin/                         command wrappers
  logs/renders.csv             append-only render log
  logs/encoder_benchmark.json  NVENC vs libx264 real-frame results
  scripts/encoder_benchmark.py
  .models/whisper/             local-only, ignored (optional stable-ts model weights)
  .venv/                       local-only, ignored (optional stable-ts environment)
  src/                         shared code
  templates/base/              scaffold copied by new-series
  series/<series>/
    style.json                 fonts, colours, captions, transitions, effects, audio, render
    fonts/
    shared/                    music, sfx, overlays
    characters.md              human-readable cast bible
    characters.json            machine-readable cast registry
    characters/<name>/         approved reference images + approved.json hashes
    locations.md
    story-so-far.md
    raw/                       ep01.txt, ep01.mp3, etc. (READ ONLY)
    episodes/<episode>/
      storyboard.json          approved, editable shot plan
      storyboard.draft.json    generated draft awaiting approval
      assets/                  episode-specific source assets
      generated/               local-only, ignored (caches, timing, audio, video, QA, samples)
```

## Commands

Invoke the `.cmd` wrappers in `bin/` directly or add `bin/` to `PATH`:

- `new-series <series-name> [--title <title>]` — scaffold a new series from `templates/base/`.
- `new-episode <series-name> <episode-name>` — create episode folders; it does not create or edit `raw/`.
- `make-video <series-name> <episode-name> [--preview] [--redraft] [--force-timing] [--stable-ts]` — validate inputs, create/reuse caption timing, draft/validate storyboard, render, QA and version the output.
- `approve-storyboard <series-name> <episode-name>` — promote a reviewed draft to approved `storyboard.json`.
- `approve-episode <series-name> <episode-name> <version>` — mark an output approved and update `story-so-far.md` / character status after user approval.

## Build workflow rules

1. `make-video` requires `raw/<episode>.txt` and `raw/<episode>.mp3`. If either is missing it must stop clearly and must not modify `raw/`.
2. Read only the selected series' files. Do not borrow another series' characters, references or assets.
3. Extract spoken narration from the raw script without paraphrasing. Scene boundaries and caption timing are generated automatically from the voiceover and script.
4. Caption timing: the default is deterministic FFmpeg speech/silence detection plus weighted script alignment (`ffmpeg_silence`), which is fast, local and model-free. **Caption wording always comes from the script**, never from ASR. Optional `--stable-ts` (or `style.json` `timing.backend = "stable_ts"`) uses the project `.venv` worker with Whisper `small` on CUDA, falling back to `base` on CUDA, then `small`/`base` on CPU if memory runs out. The optional path passes the trimmed narration script as an initial vocabulary prompt, uses transliteration-aware global alignment (with grouped matching for merged ASR words), caches raw/meta results under `episodes/<episode>/generated/`, and retries without the prompt if alignment is below 85% or an ASR gap exceeds 10 seconds. `--force-timing` invalidates the cache. WhisperX is not installed and must not be installed without approval. Do not spend more time on stable-ts unless the user explicitly asks.
5. Duration follows the voiceover for normal episodes (5–7 minutes target). The accepted 35-second EP01 hook is the only legacy exception and records that in its storyboard.
6. Before building a storyboard, list every character found in the script. Any character not present and approved in `characters.json` blocks the draft/render until the user approves it. Reuse approved reference images and component profiles; never invent or alter a look silently.
7. Before layout changes, confirm orientation. It is already confirmed as 1920x1080 landscape. Recompose, never stretch/crop.
8. Draft from `storyboard.json`-driven reusable components (locations, characters, props, camera, motion, captions, overlays). Unsupported visuals go to `new_visuals_needed`; never draw a placeholder silently. Show the storyboard and character images and wait for approval.
9. After storyboard approval, generate 3 representative sample frames and wait for approval before any full episode render or pilot.
10. Render shots in parallel with isolated subprocess workers (4 workers default), cache unchanged static layers and encoded shot segments, and support resumable chunks. Use NVENC only when detected and probed; compare it with libx264 on real frames using explicit settings (`h264_nvenc` P5/CQ19, P4/CQ18, `libx264` medium/CRF18) and keep libx264 as automatic fallback.
11. Generate a contact sheet and run export QA checks automatically after every full render: resolution, 30 fps, duration vs storyboard/VO, exact frame count, full decode, audio stream/duration/sample rate, caption wording coverage and shot coverage.
12. Log every render attempt to `logs/renders.csv` with settings, length, stage timings (audio, captions, drawing, encoding, total), file size and status. `drawing_s` is the parallel render+inline-encode stage wall time; `encoding_s` is the final concat/mux wall time; `total_s` includes contact sheet and QA.
13. Never overwrite a finished video; save `output.mp4`, `output-v2.mp4`, etc. Save progress and measurements to `PROGRESS.md` after each build step.
14. Apply rule 9 of Hard boundaries whenever a sandbox denial occurs: stop, give the exact PowerShell command/folder/purpose/success criteria, and wait for pasted output.
15. Run the CLI with system Python (which has Pillow); `.venv` is only for the optional stable-ts worker. Do not run `src.cli` with `.venv\Scripts\python.exe`.

## Storyboard contract

`storyboard.json` is the single editable episode plan. It records:

- `schema_version`, `series`, `episode`, `approval` (`draft` or `approved`), `orientation_confirmed`.
- `characters`: IDs used in the episode and whether each visual is approved.
- `timing`: duration mode (`follow_voiceover` or `legacy_explicit_timeline`), duration, VO/script paths and hashes, caption/ASR source and `unheard_words`.
- `shots`: ordered `id`, `start`, `end`, reusable `scene` (location + props + character layers), `camera` motion, `overlays`, `transition_in/out` and `visual_note`.
- `captions`: exact script wording, chunk mapping, highlight roles and word timings.
- `audio`: voiceover gain/retime, bed settings and SFX cues.
- `new_visuals_needed`: any scene, character, location or prop that must be coded before rendering.

Supported reusable scene components (recomposed for 1920x1080) are in `src/components/`: `bungalow_exterior`, `character_portrait`, `four_figures`, `bedroom_four_beds`, `doorway_chappals`, `verandah_bell`, `verandah_five_cups`, `verandah_single_cup`, plus a generic `compose` dispatcher. Unsupported visual types fail clearly and are listed in `new_visuals_needed`.

## Render logging schema

`logs/renders.csv` columns:

`timestamp, series, episode, version, settings_json, video_length_s, fps, workers, encoder, audio_s, captions_s, drawing_s, encoding_s, total_s, file_size_bytes, status, error`

## Performance and reuse contract

- Baseline (original accepted project, never rerun): total `374.7s`, audio `28.424s`, render wall `345.897s`, draw `332.801s`.
- Audio stage optimization: Gaussian ducking smoothing changed from O(n·sigma) full-rate filtering to a 1 kHz coarse filter + interpolation; EP01 audio build measured `~2.0s` vs `27.1s` before the change.
- Shot-level segment cache replaces raw RGB caching: 1080p RGB raw caches would need ~78 GB for 7 minutes; encoded shot segments are compact, resumable and concatenated with stream copy.
- Static background layer cache: PNGs keyed by scene + visual style + font hashes under `generated/render_cache/layers/`.
- Parallelism: isolated subprocess workers via `src/render_worker.py` (sandbox-safe, no multiprocessing named pipes).
- NVENC benchmark results: see `logs/encoder_benchmark.json` and README table.
- Completed after sample approval: EP01 rebuilt and verified (`output.mp4` NVENC 185.207 s, `output-v2.mp4` libx264 158.759 s, both QA PASS); 60 s development test pilot rendered (NVENC, 316.765 s, QA PASS; the temporary series was removed before GitHub packaging); 7-minute estimate ~37 min NVENC (~32 min warm-cache libx264 ratio). The libx264 run ran second with warm layer caches, so the isolated 90-frame encode benchmark is the clean encoder comparison.

## Current known caveats

- Reusable art covers the approved EP01 sets/characters/props only; new locations or props require coding and approval.
- `characters.json` contains inferred clothing/appearance details derived from approved EP01 drawings; review before extending to new episodes.
- Ama Doma and Ramesh have no approved visual; the threat (`naam-chor`) is partial-only (silhouette + pale eyes).
- WhisperX is unavailable (not installed; not approved) and was not compared.
- `stable-ts` is optional, not the default. When enabled, it is prompted with the script's opening narration to stabilize Hinglish spelling. This was tested on EP01 with an inserted unspoken script word and did not hallucinate it; ASR still listens to the audio. Flagged words mean "no confident ASR match". Prompted runs on longer repeated audio can skip segments; the code retries without the prompt and keeps the better alignment, but this path is not being developed further unless requested.
- Music/SFX beds are synthesized deterministically in `render_core.py`; `shared/music` and `shared/sfx` are scaffold folders for future supplied assets.
- Development-only `.venv/`, `.models/`, `_benchmarks/`, `.tmp/` and temporary test series (`zz-pilot-test`, `zz-pipeline-test`) were removed during GitHub cleanup and are ignored. Recreate `.venv/` and model weights only if optional `--stable-ts` is requested; never commit them.
- Storyboard scene inference is heuristic and uses the eight reusable EP01 components; review `storyboard.draft.json` and expect `new_visuals_needed` for novel locations, props or multi-character compositions.
