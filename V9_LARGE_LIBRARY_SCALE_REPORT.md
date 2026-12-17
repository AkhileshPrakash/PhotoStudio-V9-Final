# PhotoStudio V9 — Large-Library Scaling Report (2k to 100k Items)

Tested in an isolated temporary WAL database with production schema indexes (`idx_media_hidden_date_path`, `idx_person_media_name_path`, `idx_psr_status_conf`) and `ANALYZE`.

## Measured SQLite Pagination & Aggregation Latency
| Library Size | Gallery Page (`120` items @ midpoint) | Pending Review Page (`80` items sorted by confidence) | People Summary (`60` profiles) |
|---:|---:|---:|---:|
| `2,000` rows | `0.09 ms` | `0.07 ms` | `0.15 ms` |
| `20,000` rows | `0.52 ms` | `0.11 ms` | `0.96 ms` |
| `50,000` rows | `1.10 ms` | `0.12 ms` | `2.16 ms` |
| `100,000` rows | `1.90 ms` | `0.11 ms` | `4.18 ms` |

## Frontend Virtualization & Pagination Guarantees
- `GalleryGrid` (`src/components/GalleryGrid.tsx`) virtualizes rendered tiles (`<= 72` DOM items at top, middle, and bottom of a `100,000`-item array — verified in `src/tests/parity.test.ts`).
- `PeopleView` (`80`-item detail pages), `AIFaceView` (`48`-card review pages), and `VideoToPictureView` (`48`-item queue slice + search) keep DOM size strictly bounded regardless of total library scale.
- `/api/desktop/v1/library/page` provides server-side `OFFSET/LIMIT` SQLite pagination for up to 100k+ items.
