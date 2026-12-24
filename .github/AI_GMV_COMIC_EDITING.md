# AI-assisted GMV and comic editing workflows

The Ae in-app AI assistant provides three engine-backed actions.

## GMV style
For explicitly selected timeline layers, apply the upstream EffectCraft effects ec.stylize.glow, ec.time.echo, and ec.time.ccforcemotionblur, plus a short opacity fade-in at each visible composition-time start. All edits use one atomic engine.batch, so failures roll back and the operation is one undo step.

## Comic / anime style
For explicitly selected timeline layers, apply ec.stylize.cartoon, ec.stylize.findedges, and ec.stylize.posterize, with the same fade-in and atomic undo behavior.

## Automatic scene cutting
Invoke the upstream layer.sceneEditDetection operation in split mode for selected footage/precomposition layers. Analysis runs in the background. It detects image cuts; it is not audio beat analysis and is not music synchronization.

## Current scope
- The user must select timeline layers first. The workflow never guesses a target project or edits every layer by default.
- Effects remain normal editable effects with normal parameters and keyframes.
- No model-generated JavaScript, shell command, or arbitrary engine command is executed.
- Automatic BPM/onset detection, beat-grid alignment, lyric transcription, shot ranking, automatic clip selection, comic speech balloons and storyboard generation are separate capabilities, not claimed as complete.
- The output is an editable project, not a pre-rendered video. Export remains the existing render-queue workflow.
- The DeepSeek system prompt explains these exact capabilities and prohibits claims that an edit has happened without a host result.
