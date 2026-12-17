# PhotoStudio V9 — Before vs After Performance Comparison

All measurements taken on the isolated copy of the real personal library (`6,868` media items, `58` People profiles, `10,645` pending reviews) and the `105.7 MiB` (`573.96 s`, `720x1280`) real MP4 sample video.

| Operation / Metric | Before (Phase A) | After (Post-Opt) | Speedup / Delta |
|---|---:|---:|---:|
| `library/snapshot` median (`compact=1`) | `112.8 ms` (`3.806 MiB`) | `73.8 ms` (`3.203 MiB`) | `1.53x` faster, `-15.8%` payload |
| People summary API (`58` profiles) | Computed client-side in `PeopleView` | `7.3 ms` (`19.2 KiB`) | Sub-8ms server aggregation |
| Person detail page (`80` items / `60` refs) | Unpaginated client slice | `5.7 ms` media / `3.6 ms` refs | Bounded DOM + SQLite index |
| Pending reviews query (`10,645` DB rows) | Truncated to `1,000` in snapshot | `5.2 ms` (all `10,645` queryable) | `100%` queue visibility |
| V2P `inspect` cold (`105.7 MiB` MP4) | `770.7 ms` | `46.9 ms` | **`16.4x` faster** |
| V2P `inspect` cached | `266.2 ms` | `2.6 ms` | **`102.4x` faster** |
| V2P `frame_preview` scrub cold | `434.6 ms` | `50.7 ms` | **`8.6x` faster** |
| V2P `frame_preview` cached (50 ms bucket) | — | `2.7 ms` | **`161.0x` vs baseline** |
| V2P `best_picture` (`120` candidates -> top 3) | `33,960.3 ms` | `3,028.6 ms` | **`11.2x` faster** |
| Controller RSS after V2P + 100-cycle concurrency | `342.38 -> 618.32 MiB` | `272.53 -> 277.36 MiB` | **`-340.96 MiB` (`+4.8 MiB` delta)** |
| GTK3 + WebKitGTK idle full process-tree RSS | `661.97 MiB` | `655.04 MiB` | `-6.93 MiB` (`9.6%` of 6.8 GiB) |
