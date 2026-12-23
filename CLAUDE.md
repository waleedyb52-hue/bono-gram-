# Bnogram (بنوجرام) — handoff notes

The owner is Waleed, a cybersecurity student. This is his graduation project at Tuwaiq Academy, to be shown to investors. **He writes in Saudi Arabic: always reply in Arabic.**

Bnogram helps people and cafés set grind size for **V60 and espresso only**:
1. Photo of whole beans on white paper → roast level (light/medium/dark) → starting dial on *your* grinder.
2. Photo of ground coffee on the printed measuring card → particle size (D32) in microns → finer/coarser and the next dial. Each measured photo with its dial calibrates the user's own grinder.
3. Espresso coach: shot time + yield → next dial.
4. Community: people post a recipe and opinion per crop. Every grind number is converted to the reader's grinder.
5. Subscriptions: 100 SAR / 30 days, unlimited. Non-subscribers get 1 free photo per month (Riyadh time). The community is free for everyone.

## Layout

| Folder | What |
|---|---|
| `web/` | The live page, exactly as published (Arabic, black design, three.js scene). `index.html` is the source of truth now: edit it directly. |
| `web/rules.json` | The page's database rules (also declared on the live artifact). |
| `web-tests/` | Playwright tests of the page with a stand-in database that enforces the same rules (`tdb.py`). Run from `web/`: `cp ../web-tests/*.py . && PORT=8831 python3 t10.py`. They need Chrome at `/usr/bin/google-chrome` and optionally Readex Pro fonts (`BN_FONTS`). |
| `scene-src/noir.src.js` | Source of `web/scene.js` (the 3D burr). Build: `npm i && npx esbuild noir.src.js --bundle --minify --format=iife --global-name=BnStage --outfile=../web/scene.js`. |
| `server/` | Python backend (FastAPI). Not connected to the page yet. See `server/README.md` and `server/REPORT.md`. |
| `web/ph/` | Test photos (separate zip `bnogram-test-photos.zip`, unzip into `web/`). Server tests read them from there, or from `BN_PHOTOS`. |

## The live page

- It is a claude.ai artifact named «بنوجرام», slug `a521c6f2-520b-4893-aa3b-3ef218c5d0ea`, version `1797927964-6cfd`. It is private to the owner.
- Republishing needs the claude.ai artifact tools. Claude Code alone can edit the files, but cannot publish them to that artifact.
- **The artifact's CSP blocks calls to any other host**, so the page cannot reach the Python server while it lives on claude.ai.
- Data goes through `claude.use('db')` and identity through `claude.use('user')`:
  - `data/users/<id>`: each person's private state.
  - `subs/<num>` and `shop/info`: owner-written.
  - `asks/<id>`: subscription requests.
  - `desk/<num>`: names of subscribers, owner only.
  - `talk/<uid>`: community. Everyone can read it, each person writes only their own doc, and the owner can edit any doc (moderation). One doc holds `{name, items: [≤30 recipes], likes: ["<uid>/<rid>"]}`. A recipe is `{id, crop, roaster, m: v60|esp, g: grinderId|'x', x: dial in clicks | gn+xs for unlisted, dose, out, temp, time s, stars 0-5, note ≤280, at}`. Other people's docs are untrusted: `tclean()` validates, and everything is rendered escaped.
- **Grind conversion** (`model.js`, same math in `server/bnogram/ml/grinders.py`):
  - V60: `u = x2u(theirs, x)`, then `unit(yours, calibration).dial(u)`.
  - Espresso: `xB = B.esp + (xA − A.esp) · umE(A) / umE(B)`.
  - Grinder table: 12 grinders. Each entry has `a, b` (dial at 400 and 700 µm, from the Honest Coffee Guide V60 ranges) and `esp` (the usual espresso dial).

## Server (Python)

```
cd server && pip install -r requirements-dev.txt && pytest -q    # 51 tests
```

- **Accounts:** argon2 passwords, lockout, CSRF header for cookie sessions.
- **Free try:** atomic, enforced by a unique constraint, per Riyadh month. Failed photos are not counted.
- **Payments:** through Moyasar. A payment is trusted only after re-fetching it from Moyasar's API, and webhooks are idempotent.
- **Other:** owner pages, an audit log, and image checks (magic bytes, pixel limits).
- **Roast model:** a blend of a colour-feature model and a small CNN, exported as JSON and run with numpy. Results:
  - 99.94% on 1,600 held-out test beans; the page's model gets 97.56%.
  - On our own 18 card photos: 17 right, 0 wrong, 1 retake, because there is a rule: if the two readers disagree, ask for a retake.
- **Grind:** average error 2.0 clicks on DF54, leaving each photo out. A second photo of the same grind within 15 minutes is pooled with the first (error 1.8).

## Open work, in order

1. **Standalone site:** a copy of the page that talks to the Python server instead of `claude.use(...)`, then hosting with https. The owner deploys it himself; give him the steps.
2. **Community in the server:** endpoints for the same data model, so the standalone site has it.
3. **Real payments:** a Moyasar account. It needs a commercial registration or a freelance certificate.
4. **Dataset licence:** check the roast dataset (gariasmarin "Coffee Bean Dataset" / Roboflow `coffee-bean-roast`) before commercial use.
5. **More grind data:** photos from other grinders and cafés. Only DF54 is measured; the other grinders start from published ranges.
6. **Unanswered question:** which grinders he will present on. The page defaults to Timemore C3 for V60 and DF64V for espresso.
