# Modeled tines

Twenty tines span C4 through A6. Frequencies in [geometry.json](../geometry.json) come from four recordings. The [tone data](data/tine_tone_design/tones.csv) and [model settings](../audio/physical/model_settings.csv) describe the synthesis. These are engineering estimates. The preview cannot predict whether a wheel resets successfully.

The [renderer](../scripts/render_physical_discs.py) uses a fixed calibrated gain so the same score retains its level as the installed library changes. It rejects over-range mixes. The all-tines example spaces strikes by 1.4 seconds and lets the last note ring.
