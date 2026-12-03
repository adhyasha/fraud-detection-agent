# Publishing Guide: GitHub repository, live page and sharmila-adhya.com

Everything is prepared locally. Nothing has been published. Follow these steps when you are ready (about 15 minutes).

## What gets published
| Included | Left out (see `.gitignore`) |
|---|---|
| Code, tests, config, `docs/`, `README.md`, `LICENSE` (MIT) | `data/` (50 MB synthetic data; anyone can regenerate it with one command) |
| `outputs/reports/`: dashboard, PDF, Word, Excel | Raw run CSVs and JSON in `outputs/` |
| `portfolio/`: the project page and its files | `CLAUDE.md` and `.claude/` (private working instructions and local settings) |

## 1. Install Git and the GitHub CLI (once)
```powershell
winget install --id Git.Git -e
```
```powershell
winget install --id GitHub.cli -e
```
Close and reopen the terminal, then sign in to GitHub. Your browser opens; you type your password there, never in the terminal or in chat:
```powershell
gh auth login --web
```

## 2. Create the repository and push
Run these from `C:\Users\adhya\Projects\FraudAgent`:
```powershell
git init -b main
```
```powershell
git add .
```
```powershell
git commit -m "Fraud Detection Agent: Wave 1 engine, reports, dashboard and portfolio page"
```
```powershell
gh repo create fraud-detection-agent --public --source . --push --description "Explainable multi-agent fraud detection for a fictional Canadian bank (synthetic data)"
```

## 3. Turn on the live page (GitHub Pages)
```powershell
gh api -X POST "repos/{owner}/fraud-detection-agent/pages" -f build_type=workflow
```
You can also do this on the GitHub website: **Settings > Pages > Source = GitHub Actions**. The "Publish portfolio page" workflow then runs. After about a minute the page is live at:
`https://<your-github-username>.github.io/fraud-detection-agent/`
with the dashboard at `.../fraud-detection-agent/dashboard.html`.

Add the GitHub button to the project page, then push again:
```powershell
python -m fraud_agent.reports.portfolio --repo-url https://github.com/<your-github-username>/fraud-detection-agent
```
```powershell
git commit -am "Link project page to repository"; git push
```

## 4. Link it from sharmila-adhya.com
Your site is a single page built with Claude. Add a project card in its work/highlights section, linking to the live page above. Claude can make this edit to the site artifact once you confirm the URL. You then republish the site wherever sharmila-adhya.com is hosted.

Optional: to serve the page as `sharmila-adhya.com/fraud-agent/`, copy the contents of `portfolio/` into a `fraud-agent/` folder on your web host.

## Keeping it up to date
After any change to the rules or data:
```powershell
python run.py
```
```powershell
python -m fraud_agent.evaluation.evaluate
```
```powershell
python -m fraud_agent.reports.portfolio
```
```powershell
git add .; git commit -m "Refresh results"; git push
```
The tests run on GitHub on every push; the page republishes automatically.

## Before you publish: checklist
- [ ] Every page says "synthetic data, fictional bank" (already on the dashboard, reports and project page).
- [ ] No names: people appear by ID and role only (covered by an automated test).
- [ ] Nothing links the project to your real employer (checked: none found in the public files).
- [ ] You are comfortable with the MIT licence (others may reuse the code with credit).
