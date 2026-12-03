# Performance results (T76, AB#143)

Load test of the Smart SIS API on a developer machine. Tool: `tools/load/loadtest.mjs` (autocannon 7.15.0).
Raw numbers: `tools/load/results/*.json`. Simulated data only (SR-23).

## December 3 presentation check

Release API on loopback with SQL Server LocalDB and the existing `SmartSisReleasePerf20261202` fixture from `tools/load/university-fixture.sql` (5,000 simulated students, 25,000 historical enrollments, 50,000 scores). The runner used 100 student accounts. The Compose build and Edge checks overlapped the first run on the same workstation.

| Measurement | Outcome |
|---|---|
| 100 simultaneous enrollments for 5 seats | 5 enrolled, 5 seats taken, 75 full-section refusals, 20 duplicate-course refusals, zero HTTP 5xx |
| 14 endpoints at 10 connections, 5 seconds each | 8,827 completed requests, zero non-2xx or recorded errors. **Run failed** because announcements and admin charges completed zero requests in their measurement windows. Schedule p99 was 1,777 ms. |
| Both affected endpoints, same concurrency, 25 seconds each | Announcements completed 11,951 requests (p99 44 ms). Admin charges completed 3,565 (p99 173 ms). Zero non-2xx, errors or timeouts. |

Commands from `tools/load`, with the release API pointed at the separate load database:

```powershell
node loadtest.mjs --base http://127.0.0.1:5192 --users 100 --connections 10 --duration 5 --race-capacity 5 --out results/demo-5000.json
node loadtest.mjs --base http://127.0.0.1:5192 --users 100 --connections 10 --duration 25 --skip-race true --only 'GET /api/announcements,GET /api/admin/finance/charges' --out results/demo-5000-recheck.json
```

These measurements cover a bounded local run. Production latency and capacity remain unverified. The repository specifies no numeric latency acceptance target.

## Method
- API: `dotnet run -c Release --no-launch-profile` on `127.0.0.1`, SQL Server LocalDB, fresh database per run
  (migrations + dev seed, `AiService:BaseUrl` pointed at an unused port).
- Client and server ran on the **same machine** (Windows 11, i7-13620H 16 threads, 32 GB), so they compete for CPU.
  Use `127.0.0.1`, not `localhost` (IPv6 fallback adds seconds on Windows).
- The script creates N simulated students (`4100001…`, `load<id>@smartsis.local`) via the admin API and logs them in.
- Each endpoint: 2 s warm-up, then 15 s of keep-alive connections. Every request uses a random student's token
  (admin lists use the admin token). Login uses at most 10 connections because BCrypt (work factor 11) is CPU-bound by design.
- autocannon reports p50 / p90 / p99, not p95.
- Run: `cd tools/load && npm install && node loadtest.mjs --base http://127.0.0.1:5080 --users 60 --connections 25 --duration 15 --out results/run.json`.
  It mutates the database; use a throw-away one.

## Scenarios
1. **Seat race (rule E6):** a section with 5 (or 10) seats, one enroll per student fired at the same moment (60 or 100 students).
   Pass = exactly `capacity` succeed, `seatsTaken == capacity`, no 5xx.
2. **Read endpoints:** login, catalog, cart, my enrollments, schedule, grades, attendance, finance, announcements,
   notifications (+ unread count), admin users page, admin charges, admin support.

## Seat race result
| Build | Students / seats | Succeeded | seatsTaken | 5xx | Wall time |
|---|---|---:|---:|---:|---:|
| Before T75 | 60 / 5 | 5 | 5 | 0 | 372 ms |
| Current main | 60 / 5 | 5 | 5 | 0 | 2306 ms |
| Before T75 | 100 / 10 | 10 | 10 | 0 | 237 ms |
| Current main | 100 / 10 | 10 | 10 | 0 | 178 ms |

Capacity is never exceeded. The 60-student wall time on main (2.3 s) is the first request burst after a cold start
(connection pool and JIT warm-up) and is not a regression: the 100-student run on the same build took 178 ms.

## T75 effect: before vs after (25 connections, 60 students)
Before = commit `cadd778` (parent of T75), after = current main. Release builds, each on its own fresh LocalDB database.

| Endpoint | req/s before | req/s after | p50 ms before | p50 ms after | p99 ms before | p99 ms after |
|---|---:|---:|---:|---:|---:|---:|
| `POST /api/auth/login` (10 conn) | 37 | 23 | 254 | 345 | 409 | 2635 |
| `GET /api/catalog/courses` | 2203 | 1750 | 9 | 11 | 30 | 42 |
| `GET /api/cart` | 3229 | 3048 | 6 | 7 | 29 | 22 |
| `GET /api/enrollment/my` | 4447 | 3717 | 4 | 5 | 18 | 21 |
| `GET /api/schedule/my` | 5113 | 4017 | 4 | 5 | 14 | 19 |
| `GET /api/grades/my` | 3588 | 2373 | 6 | 8 | 19 | 39 |
| `GET /api/attendance/my` | 4597 | 2860 | 4 | 7 | 13 | 28 |
| `GET /api/finance/my` | 5801 | 5219 | 3 | 3 | 16 | 18 |
| `GET /api/announcements` | 2911 | 2571 | 7 | 8 | 21 | 26 |
| `GET /api/notifications` | 6227 | 4028 | 3 | 4 | 8 | 23 |
| `GET /api/notifications/unread-count` | 7753 | 6688 | 2 | 3 | 8 | 12 |
| `GET /api/admin/users?page=2` | 3396 | 2792 | 6 | 7 | 20 | 25 |
| `GET /api/admin/finance/charges` | 3739 | 3409 | 6 | 6 | 17 | 18 |
| `GET /api/admin/support` | 3880 | 3120 | 5 | 6 | 17 | 28 |

**Reading this honestly:** on the small dev dataset T75 gives **no measurable improvement**; the "after" run is 5-40 %
slower on most rows. We do not claim T75 made these endpoints faster. Likely reasons: with only dozens of rows per table
SQL Server scans are already cheap, so indexes and `AsNoTracking` cannot help much; run order, database state and JIT warm-up differed between the two runs;
single runs on a shared desktop vary by 10-30 %. T75's value (bounded page size,
no unbounded lists, indexes for large tables) is aimed at production-size data, which we did not generate. All rows
had 0 % errors in both builds.

## 50 connections, 100 students (current main vs before T75)
| Endpoint | Conn. | req/s | p50 ms | p90 ms | p99 ms | Errors |
|---|---:|---:|---:|---:|---:|---:|
| `POST /api/auth/login` | 10 | 31 | 311 | 412 | 600 | 0 % |
| `GET /api/catalog/courses` | 50 | 2036 | 21 | 34 | 59 | 0 % |
| `GET /api/cart` | 50 | 3383 | 13 | 21 | 35 | 0 % |
| `GET /api/enrollment/my` | 50 | 3332 | 11 | 20 | 60 | 0 % |
| `GET /api/schedule/my` | 50 | 3693 | 11 | 20 | 44 | 0 % |
| `GET /api/grades/my` | 50 | 3276 | 13 | 21 | 37 | 0 % |
| `GET /api/attendance/my` | 50 | 4018 | 10 | 17 | 36 | 0 % |
| `GET /api/finance/my` | 50 | 6671 | 6 | 10 | 19 | 0 % |
| `GET /api/announcements` | 50 | 3162 | 13 | 22 | 45 | 0 % |
| `GET /api/notifications` | 50 | 5397 | 8 | 13 | 26 | 0 % |
| `GET /api/notifications/unread-count` | 50 | 6349 | 6 | 11 | 29 | 0 % |
| `GET /api/admin/users?page=2` | 50 | 2361 | 17 | 32 | 87 | 0 % |
| `GET /api/admin/finance/charges` | 50 | 3285 | 13 | 21 | 38 | 0 % |
| `GET /api/admin/support` | 50 | 3617 | 12 | 20 | 39 | 0 % |

No errors, no non-2xx, every read endpoint p99 below 90 ms at 50 concurrent connections. The pre-T75 build at 50
connections was within the same range (see `results/pre-t75-50conn.json`; e.g. admin users p99 32 ms vs 87 ms).
Login is bound by BCrypt, about 30 logins per second on this machine, which is intended.

## Caveats
- Same-machine client and server, one run per configuration, no repeats: differences below ~30 % are noise.
- Small dataset (seeded dev data plus 60-100 load students) in the sections above; production-size data is in the last section.
- LocalDB, not the Docker SQL Server container; no network between client and API; Release build, no TLS.
- Warm cache: students request the same few tables repeatedly. Write paths other than the seat race (grading, attendance,
  payments) and the AI service are not load tested.
- Earlier exploratory runs (a previous session, `before/after.json`) showed numbers about 10x slower (p50 30-100 ms) and
  an apparent T75 gain; they could not be reproduced under a controlled Release build and were discarded.
- A requirement target is not stated in the repository. The runs above give measurements only; the last section
  tests against a target chosen for T84.

## Production-size data against a stated target (T84, AB#151)

**Target:** p90 under 500 ms per endpoint, 0 % errors. No response-time target is written anywhere in `docs/`
(PROJECT.md has none), so this one was chosen for this test; change it if the course states another.

**Data** (throw-away database `SmartSisLoad`, made by `tools/load/seed-production-size.sql`, simulated only):
5,000 students, 100 courses x 3 = 300 sections in the current term, 25,013 enrollments (5 per student, spread evenly),
5,008 charges (a third part-paid), 15,023 notifications. Students share the dev password hash.
Build: Release, LocalDB, same machine as the client (see Method above), 25 connections, 15 s per endpoint after a 2 s warm-up.
Requests use 200 students spread over the whole 5,000 (`--no-create --first-id 4200001 --total 5000 --users 200`).

| Endpoint | Conn. | Req/s | p50 ms | p90 ms | p99 ms | Errors | p90 < 500 ms |
|---|---:|---:|---:|---:|---:|---:|---|
| `POST /api/auth/login` | 10 | 40 | 244 | 283 | 335 | 0.0% | **Pass** |
| `GET /api/catalog/courses` | 25 | 240 | 97 | 139 | 261 | 0.0% | **Pass** |
| `GET /api/cart` | 25 | 1985 | 11 | 17 | 27 | 0.0% | **Pass** |
| `GET /api/enrollment/my` | 25 | 2578 | 7 | 14 | 41 | 0.0% | **Pass** |
| `GET /api/schedule/my` | 25 | 1138 | 16 | 40 | 94 | 0.0% | **Pass** |
| `GET /api/grades/my` | 25 | 815 | 24 | 55 | 122 | 0.0% | **Pass** |
| `GET /api/attendance/my` | 25 | 1029 | 18 | 41 | 119 | 0.0% | **Pass** |
| `GET /api/finance/my` | 25 | 1105 | 17 | 39 | 121 | 0.0% | **Pass** |
| `GET /api/announcements` | 25 | 2516 | 8 | 14 | 25 | 0.0% | **Pass** |
| `GET /api/notifications` | 25 | 4095 | 5 | 9 | 19 | 0.0% | **Pass** |
| `GET /api/notifications/unread-count` | 25 | 1785 | 6 | 28 | 133 | 0.0% | **Pass** |
| `GET /api/admin/users?page=2` | 25 | 490 | 42 | 87 | 165 | 0.0% | **Pass** |
| `GET /api/admin/finance/charges` | 25 | 227 | 100 | 170 | 305 | 0.0% | **Pass** |
| `GET /api/admin/support` | 25 | 312 | 72 | 136 | 252 | 0.0% | **Pass** |

**Result: all 14 endpoints pass.** The slowest p90 are admin charges (170 ms), catalog (139 ms), admin support (136 ms)
and admin users (87 ms). Nothing missed the target, so no endpoint was changed.

Seat race on this data (200 students, 5 seats): 5 succeeded, `seatsTaken` 5, 195 got "section full", 0 server errors,
541 ms for all 200 requests.

Compared with the 100-student runs above, the list endpoints are slower: catalog p50 21 -> 97 ms, admin charges 13 -> 100 ms,
admin users 17 -> 42 ms, admin support 12 -> 72 ms. These are the unbounded-by-student queries (whole catalog, whole
table pages), as expected with 50x the rows; the student's own pages (cart, enrollments, notifications) stayed within a few ms.

Caveats: one run, no repeats; client and server on one machine; LocalDB, not the Docker SQL container; the seed is evenly
spread (a real term has hot sections and hot days); only reads are timed besides the seat race; the 200 sampled students
are a sample, not all 5,000. Reproduce:
`sqlcmd -S "(localdb)\MSSQLLocalDB" -E -d SmartSisLoad -i tools/load/seed-production-size.sql` (after the API has created
the schema once on that database), then `node tools/load/loadtest.mjs --base http://127.0.0.1:5280 --no-create --first-id 4200001
--total 5000 --users 200 --connections 25 --duration 15 --out results/prod-size-25conn.json`.
