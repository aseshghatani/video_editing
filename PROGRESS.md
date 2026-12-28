# Horror Template Progress

Updated: 2026-12-28

## Current Status

- Inspection/audit: complete. The original accepted `Export/` project and `RAW/` inputs were not modified; all work is inside `horror-template/`.
- Orientation: confirmed **1920x1080 landscape, 16:9, 30 fps**. Layouts are recomposed for 16:9; visuals are not stretched or cropped.
- Character sheet, EP01 storyboard, and the 3 landscape sample frames were approved by the user.
- Legacy exception: the accepted 35-second EP01 hook remains the only fixed-timeline episode (`timing.mode = legacy_explicit_timeline`). Normal episodes follow the voiceover duration.
- Caption timing: **simple deterministic FFmpeg speech/silence + weighted script alignment is the default**. `stable-ts` remains available only via `--stable-ts` (or `timing.backend = "stable_ts"`). Per user instruction, no further stable-ts work is planned.
- ASR environment (`.venv`, optional, local-only): `torch==2.11.0+cu128` (CUDA available on RTX 3050 Ti), `torchaudio==2.11.0+cu128`, `stable-ts==2.19.1`, `openai-whisper==20250625`; pinned in `requirements.txt`. The CLI itself runs on system Python (Pillow installed there; `.venv` has no Pillow). `.venv/` and `.models/` were removed during GitHub cleanup and can be recreated locally when needed.
- WhisperX: not installed (installation requires approval), so a stable-ts vs WhisperX comparison was not run.
- Render logging, structure, commands, reusable components, parallel rendering, layer/segment caching, resumable chunks, NVENC benchmark, full EP01 rebuild, and 60-second pilot are complete and tested. Temporary test series, benchmark copies, caches, `.venv/` and `.models/` were removed for GitHub packaging.

## Build Steps

1. Render logging: complete. `src/render_log.py` writes `logs/renders.csv` with settings, duration, workers, encoder, audio/captions/drawing/encoding/total timings, file size, status and error; tests pass.
2. Structure: complete. Shared code in `src/`; each `series/<name>/` has `style.json`, `fonts/`, `shared/`, character files and approved reference images, `locations.md`, `story-so-far.md`, read-only `raw/` inputs and `episodes/`. Template audio defaults use `voice_tempo=1.0`; legacy EP01 carries its own 1.07x timeline in `src/legacy_ep01.py`.
3. Commands: complete. `new-series`, `new-episode`, `make-video <series> <episode> [--preview] [--redraft] [--force-timing] [--stable-ts]`, `approve-storyboard` and `approve-episode` are wired through `src/cli.py` and `bin/*.cmd`. Missing `raw/` inputs stop clearly; `raw/` is never modified; finished videos are versioned as `output.mp4`, `output-v2.mp4`, etc.
4. Reusable components and storyboard-driven rendering: complete for the approved EP01 art set. `storyboard.json` drives locations, characters, props, camera motion, overlays, captions and audio cues. Generic drafts group captions into shots up to ~3 seconds by default and map known beats to existing components (bungalow, four figures, beds, slippers, bell, five cups, single cup, character portraits). Unsupported visuals are listed in `new_visuals_needed` instead of drawn as placeholders. Video length follows the voiceover.
5. Speed: complete. Parallel isolated workers, static PNG layer cache, encoded MP4 shot-segment cache and resumable chunks are implemented. NVENC is used only after a live probe; `libx264` remains the automatic fallback. Real-frame benchmark results are in `logs/encoder_benchmark.json`.
6. Caption alignment: complete. Default is deterministic FFmpeg silence detection + weighted script alignment (`ffmpeg_silence`), fast and model-free, preserving exact script wording. Optional `--stable-ts` runs the `.venv` worker with Whisper `small` on CUDA (fallback `base` on CUDA, then `small`/`base` on CPU), passes a trimmed script prompt, uses phonetic transliteration + global DP alignment + grouped matching, caches under `generated/`, and reports `unheard_words` / `low_confidence_words`. Prompted runs auto-retry without the prompt if alignment <85% or a >10s ASR gap; the better result is kept.

## Measurements

### Baseline (original accepted project; not rerun)

- Total: `374.7 s`
- Audio: `28.424 s`
- Full render wall: `345.897 s`
- Frame drawing: `332.801 s` (1050 frames, 35.0 s, 1920x1080, 30 fps)

### Optimised stages measured in `horror-template/`

- Audio build: EP01 ~`27.1 s` before Gaussian ducking optimization, ~`2.0 s` after; measured `1.760 s` (EP01 NVENC) and `2.745 s` (60 s pilot).
- Alignment performance (optional stable-ts): 1,023 script tokens vs 1,034 ASR words took `18.966 s` before precomputed phonetic keys/pruning and `0.386 s` after, with identical results.
- Simple caption timing (default): 60 s pilot draft (including FFmpeg silence detection + 22 caption phrases + 19-shot draft) completed in `0.247 s` total CLI wall time; no GPU/model/network use.
- Optional stable-ts on EP01 (43.886 s Hindi VO):
  - Unprompted Devanagari ASR: `small` / CUDA, 91 words, ~19.1 s worker; 88/93 matched (`0.9462`), 5 flagged (`caretaker`, `wala`, `verandah`, `sirf`, `cup`).
  - Script-prompted ASR: `small` / CUDA, 94 words, ~11.9 s end-to-end draft; 93/93 matched (`1.0`), 0 unheard, 0 low-confidence. Cached re-run `0.14 s`.
  - Prompt-leakage check: inserting unspoken `bahut` was not hallucinated; kept in script captions and flagged unheard (`0.9894`).
- Encoder benchmark (90 real 1920x1080 EP01 frames / 3.0 s):

| Setting | Encode | Speed | Size | Bitrate | Decode | SSIM |
|---|---:|---:|---:|---:|---|---:|
| NVENC P5 CQ19 | 0.740 s | 121.55 fps | 6.33 MB | 16.9 Mbps | OK | 0.98165 |
| NVENC P4 CQ18 | 0.587 s | 153.30 fps | 6.55 MB | 17.5 Mbps | OK | 0.98192 |
| libx264 medium CRF18 | 2.507 s | 35.89 fps | 4.16 MB | 11.1 Mbps | OK | 0.97960 |

### Full EP01 rebuild (both QA PASS)

- `output.mp4` (NVENC `h264_nvenc`, P5/CQ19): 35.0 s, 1050 frames, 74,451,957 bytes (71.0 MB), 17.02 Mbps; audio `1.760 s`, captions `0.163 s`, drawing `176.463 s` (aggregate worker draw 609.09 s), encoding `1.141 s`, total `185.207 s`; SHA-256 `B810739C678ED4DD58F26709A5C040F5D81EBFF692C50339A0BCBFEE389D0B12`.
- `output-v2.mp4` (libx264 medium/CRF18): 35.0 s, 1050 frames, 45,460,991 bytes (43.35 MB), 10.39 Mbps; audio `1.799 s`, captions `0.161 s`, drawing `150.619 s` (aggregate worker draw 483.95 s), encoding `1.070 s`, total `158.759 s`; SHA-256 `7F7E6BDCE6CD9E7F1BA52D9D7A5CD1BED01E059177F671A0CA103BA2E8735AD3`.
- Insight: drawing dominates (~95% of wall time). The libx264 run ran second and reused warm static-layer caches, so its lower wall time is not a pure encoder-speed comparison; the isolated 90-frame benchmark shows NVENC encoding 3.4x faster at larger files. `libx264` remains the fallback.

### 60-second test pilot (development only; removed before GitHub packaging)

- Clearly labelled temp test only (EP01 VO/script repeated to 60 s); not production canon.
- 60.0 s, 1800 frames, 19 shots, 1920x1080, 30 fps, NVENC `h264_nvenc`; 124,565,800 bytes (118.8 MiB / 124.6 MB, 16.61 Mbps).
- Audio `2.745 s`, captions `0.155 s`, drawing `304.956 s`, encoding `1.734 s`, total `316.765 s`; QA PASS.
- Simple caption timing (`ffmpeg_silence`): 28 speech intervals, 22 phrases, exact caption wording PASS (124/124 words), no ASR used.
- Caption animation verified from extracted frames: word-by-word reveal, amber/red highlights, serial-bug fade-in, hard-cut shot changes.
- SHA-256 `7DE292E53647A0AC27C4E752D00C3816D291C633D09F343892D7AB39572E20ED`.
- The temporary test series and its artifacts were removed before GitHub packaging.

### Before/after and 7-minute estimate

- Baseline `374.7 s` -> EP01 NVENC `185.207 s` (2.02x faster) / EP01 libx264 `158.759 s` (2.36x faster, warm layer cache).
- Per video second: EP01 NVENC `5.292 s/s`; 60 s pilot NVENC `5.279 s/s`; EP01 libx264 warm-cache `4.536 s/s`.
- 7-minute (420 s) estimate on this machine: **~2,217-2,223 s (~36.9-37.1 min)** with NVENC cold-cache behavior; **~1,905 s (~31.8 min)** if the warm-cache libx264 ratio holds. Drawing is ~35.6 min of that; audio ~19 s; final mux ~2-3 s; captions prep negligible.

## Approval Artifacts

- Approved 3 landscape sample frames:
  - `series/dhundh-ki-pukaar/episodes/ep01/generated/samples/sample_01_bungalow_title_1.20s.jpg`
  - `series/dhundh-ki-pukaar/episodes/ep01/generated/samples/sample_02_five_cups_22.30s.jpg`
  - `series/dhundh-ki-pukaar/episodes/ep01/generated/samples/sample_03_dry_cup_eyes_33.60s.jpg`
- Local/ignored outputs (not committed to Git):
  - `series/dhundh-ki-pukaar/episodes/ep01/generated/output-v2.mp4` (libx264 comparison)
  - `series/dhundh-ki-pukaar/episodes/ep01/generated/qa/contact_sheet.jpg`
- Approved character sheet: `series/dhundh-ki-pukaar/characters/character_sheet.jpg`
- Approved EP01 storyboard: `series/dhundh-ki-pukaar/episodes/ep01/storyboard.json`
- Removed before GitHub packaging: `series/zz-pilot-test/`, `series/zz-pipeline-test/`, `_benchmarks/`, `.tmp/`, `.venv/`, `.models/` and Python/temporary caches.

## Awaiting User Input

- None blocking for the template. Optional: approve installing WhisperX if a stable-ts vs WhisperX comparison is still required (not planned per latest instruction).
- The next production step is a new 5-7 minute script + voiceover placed in `series/<series>/raw/`; draft/storyboard approval is required before rendering.

## Known Limitations

- Reusable art covers only the approved EP01 sets, characters and props. New locations, props or multi-character compositions must be coded and listed in `new_visuals_needed`; scene inference is heuristic and tuned to Hinglish/Latin keywords, so Devanagari-only scripts will need manual scene edits or added keywords.
- `characters.json` includes inferred ages/clothing/relationships from the approved drawings and planning script; review before extending the series bible.
- `Ama Doma` and `Ramesh` have no approved visual. The threat (`naam-chor`) is approved as partial only (silhouette + pale eyes).
- WhisperX is not installed and has not been compared.
- `stable-ts` is optional and not being developed further unless requested. Flagged words mean "no confident ASR match"; exact spoken-vs-omitted verification still requires listening/review.
- Music/SFX beds are synthesized deterministically in `src/render_core.py`; `shared/music` and `shared/sfx` are scaffold folders for future supplied assets.
- The CLI requires system Python (Pillow installed); `.venv` is only for optional stable-ts and is not tracked. Whisper model weights are downloaded to `.models/whisper/small.pt` only when optional stable-ts is enabled and are also not tracked.
