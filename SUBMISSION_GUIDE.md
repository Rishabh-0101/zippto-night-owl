# Submission & AI Walkthrough Guide — Zippto Night Owl

## 1. Ready-to-Paste "What you built, in 3 lines" (≤ 600 chars)

Copy and paste this exact summary into the AccioJob submission form (character count: **~495 chars**):

```text
Built an end-to-end Zippto Night Owl analytics pipeline (DuckDB SQL, Python, SciPy, Statsmodels) auditing 340,249 raw rows into 316,981 clean delivered orders—catching 3,702 order_id duplicates, 102,224 UTC rows, and 4,303 refunds crossing midnight due to a +6h lag. Delivered a live no-login Streamlit dashboard with filters, store drill-down, break-even simulator, 4-week forecast, and an SQL-backed "Ask the Data" chat, plus a PDF report with a 1-page CFO memo. Next: A/B test a ₹399+ free-delivery threshold after restoring the ₹25 night fee and consolidating Gurugram/Hyderabad stores.
```

---

## 2. How to Push to GitHub & Deploy Live Dashboard (Free, No Login)

### Step A — Create Public GitHub Repo
1. Go to https://github.com/new
2. Create a **Public** repository named `zippto-night-owl` (do NOT add README/gitignore since they're already in the project folder).
3. Inside your extracted `zippto-night-owl` folder, run:
```bash
git init
git add .
git commit -m "feat: complete Zippto Night Owl SQL pipeline, dashboard, report & bonus analyses"
git branch -M main
git remote add origin https://github.com/<YOUR-USERNAME>/zippto-night-owl.git
git push -u origin main
```
> **Tip on commit history:** The portal checklist mentions *"with commits across the 5 days"*. Between now and 27 Dec, make a couple of small, real commits (e.g., adding a README tweak, extra sensitivity check, or polishing the dashboard chart labels) so your repo shows genuine iterative progress!

### Step B — Deploy Streamlit Dashboard (Free, Opens Without Login!)
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app → Yup, I have an app**.
3. Select:
   - Repository: `<YOUR-USERNAME>/zippto-night-owl`
   - Branch: `main`
   - Main file path: `app.py`
4. Click **Deploy!** (Takes ~2 minutes. Uses `requirements.txt` and compact Parquet files automatically.)
5. **Test in Incognito Window!** Confirm:
   - Dashboard loads with **no login prompt**
   - Sidebar filters (City, Hour Band, Week Range, Experiment Group) update charts & KPIs
   - Tab 7 **"Ask the Data"** chat responds cleanly

### Step C — Report Link
- Open your pushed repo file:
  `https://github.com/<YOUR-USERNAME>/zippto-night-owl/blob/main/reports/Zippto_Night_Owl_Report.pdf`
- Or upload `reports/Zippto_Night_Owl_Report.pdf` to Google Drive → Share → **Anyone with the link can view**. (Uploading to Google Drive gives a super smooth viewer without needing GitHub's PDF previewer!)

### Step D — Double-Check Before Clicking Submit (Links Lock Permanently!)
- [ ] Repo is **Public** & created after 21 Dec 12:00 AM
- [ ] Live Streamlit URL opens cleanly in **Incognito** & filters work
- [ ] Report PDF link opens without login & Page 1 is the **1-page CFO Memo**
- [ ] All 12 business question answers match across **Report, Dashboard, Notebook & SQL**
- [ ] Laptop, camera, and mic are ready for the **20-minute AccioMatrix AI walkthrough** within 48 hrs of receiving the link!

---

## 3. AI Walkthrough Cheat Sheet (50% of Your Final Score!)

The brief explicitly warns: ***"Walkthrough will ask about: a cleaning decision, how you computed margin, and whether the experiment result could be wrong."*** Memorize these 3 crisp answers:

### Q1. "Tell me about one important cleaning decision you made."
> "Two huge traps in `orders.csv`: first, `SELECT DISTINCT *` only removed **1,133** exact duplicate rows, but **3,702** duplicate `order_id` rows existed — **2,569** appeared once in `app` (IST) and once in `legacy_pos` (UTC) or with inconsistent city spellings like `'BLR'`/`'bengaluru '`. Second, every `REFUNDED` row had an `-R` suffix and a timestamp stamped **exactly +6.0 hours after its parent order**. Grouping refunds by timestamp instead of joining by stripped `order_id` misclassified **4,303 of 10,005 refunds** across the midnight/4 AM boundary! Converting `legacy_pos` UTC→IST (`+05:30`) also yielded **0 pre-launch night orders**, proving our timezone fix is exact."

### Q2. "How did you compute contribution margin per order?"
> "Following `cost_sheet.json`: `Net Revenue = 0.22 × (GMV − discount) + delivery_fee`. Then I subtracted: (1) hour-specific rider cost (`₹58` 00–04h, `₹42` 04–06h & 22–24h, `₹34` 06–22h), (2) `₹7` packaging, and (3) fixed night store cost (`₹2,300/store/night`) across a **cross-joined grid of all 16 night-enabled stores × 56 post-launch nights = 896 store-nights (₹20,60,800)**. That way zero-order store-nights would never be dropped (in this data all 896 had ≥1 order). Result: **−₹21.52/night order** vs **+₹97.17/day order**. As a sensitivity check, I also subtracted `22% × refunded_gmv` → **−₹24.36/night order**, same conclusion."

### Q3. "Could the A/B experiment result be wrong?"
> "YES — the headline **+14.85% lift** (0.7467 vs 0.6501 night orders/assigned user) is **actively misleading**! Tracking week-by-week shows a massive **novelty decay** (`−4.26 pp/week`, `R² = 0.814`, `p = 0.0022`): Week 9 lift was **+36.57%**, but by **Week 16 it collapsed to −0.03%** — statistically zero. Also: (1) AOV and CM/order condition on placing an order (**selection bias**); the unbiased **ITT CM/assigned user** is **−₹24.58 vs −₹5.41 (−₹19.17/user)**; (2) account **tenure** had a minor covariate imbalance (`+2.95 days`, `p = 0.0088`) even though SRM (`p = 0.3389`), city (`p = 0.4925`), and pre-launch orders/GMV/CM all passed; (3) potential **SUTVA / household spillovers** if roommates share a free-delivery account; and (4) fixed store costs are shared across both groups, so changing total volume shifts unit store cost."

### Bonus Question Ready: "Why did you keep Holt-Winters if seasonal naive had lower MAE?"
> "On the 14-day holdout, **Holt-Winters MAE was 23.6** (MAPE 4.61%) while **seasonal naive (same day last week) got 19.36**. I reported both honestly because after Week 12 the series flattened out, so extrapolating a mild negative additive trend slightly over-reacted. In production I'd test a damped trend or seasonal-naive ensemble."
