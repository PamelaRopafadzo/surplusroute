# matching-service

Decides which charities should receive each surplus offer (M2, sections 6.4 and 6.5).

So far (M4 step 1) it stores each charity's **profile**: location, daily capacity and accepted food categories.

| Method | Path | Who | What |
|---|---|---|---|
| PUT | `/charities/me` | charity coordinator | Create or update own profile |
| GET | `/charities/me` | charity coordinator | Read own profile (404 until set) |
| GET | `/charities` | admin | All charity profiles |

Locations must be in the Warsaw area, because the k-d tree projects coordinates onto a flat grid around Warsaw.

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`.
