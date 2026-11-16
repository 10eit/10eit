# Talking-food status diary

The profile's [status card](../assets/status_trajectory.png) records public
GitHub statuses in the form `会说话的<食物>`. Recording began on November 16, 2026.
No synthetic demo intervals are included in the live history.

## Automatic updates

`.github/workflows/update-status.yml` polls at minute 17 of every hour. Changes
and weekly refreshes generate a new card; unchanged hourly checks do not commit.
Manual runs and changes to the workflow or scripts force a render.

The workflow uses `GITHUB_TOKEN` for API reads and generated-file commits. If
GitHub refuses the status query with that installation token, configure a classic
PAT with `read:user` as the repository Actions secret `STATUS_PAT`. Never put a
token in a tracked file. No OpenAI key or external server is needed.

GitHub schedules can be delayed. Brief changes between polls can be missed.
Intervals use first-observed timestamps (UTC, exclusive end), not inferred change
times. Clearing a status, an expired status, or switching to another message
format closes the active interval. Organization-only statuses are not published.
Display times use Asia/Shanghai. Durations count complete observed days.

## Rendering

- Actual emoji are saved with each interval, including emoji-only changes.
- Artwork comes from the [GitHub emoji API](https://docs.github.com/en/rest/emojis/emojis).
  The PNG is rendered at 3× resolution; SVG embeds artwork and outlines text.
- Multilingual MiniLM embeddings are cached in `data/food_embeddings.json`.
  Seven fixed reference foods define a normalized PCA projection; new foods do
  not change existing coordinates. Reference foods are not historical records.
- Near-overlapping artwork is offset with a leader to the original coordinate.
  Arrows follow observations; a blue ring marks the current food. A repeat food
  uses the same node and its latest emoji. Two-dimensional distances are approximate.
- The first observation is a single node; changing food starts the trajectory.

## Local maintenance

Install `requirements.txt`. For uncached foods also install
`requirements-embeddings.txt`. On Linux install `fonts-noto-cjk`.

```sh
python scripts/fetch_status.py --login 10eit --out data/current_status.json
python scripts/update_history.py --current-file data/current_status.json --force
python -m unittest discover -s tests -v
```

Set `GITHUB_TOKEN` or `STATUS_PAT` in the environment for the fetch. Preserve the
history and caches in `data/` and the artwork in `assets/emoji/`.

See [GitHub's schedule documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
for scheduling delays and automatic disabling in inactive public repositories.
