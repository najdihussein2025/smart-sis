# Real Safari check (T85, AB#152)

**Manual.** WebKit in Playwright (Windows) is the closest we can test without a Mac or an iPhone, but it is not Safari:
iOS Safari has its own viewport, keyboard, date and scroll behaviour. Someone with a Mac (Safari) or an iPhone/iPad has to
run this list once on the final build. Simulated data only (SR-23): use the dev accounts, never real students.

Tester: __________  Device / Safari version: __________  Date: __________  Build (git commit): __________

## 1. Open the app from another device

The phone/Mac and the PC must be on the same Wi-Fi.

**Option A: dev stack from source (PC, three terminals)**
```powershell
# 1. API (Release), from backend/. Needs the SQL Server from docker compose or LocalDB, and Jwt__Key set.
dotnet run -c Release --no-launch-profile --project src/SmartSis.Api

# 2. Build the web app and serve it on the LAN, from frontend/. /api is proxied to the API on this PC.
npm run build
npx vite preview --host 0.0.0.0 --port 5173 --strictPort

# 3. Find the PC's address (use the Wi-Fi adapter's IPv4)
ipconfig
```
Open `http://<PC-IPv4>:5173` in Safari (for example `http://192.168.1.20:5173`).
The browser only talks to port 5173; the proxy forwards `/api` to `http://localhost:5080`, so the API does not need to be
reachable from the phone.

**Option B: Docker (the whole stack, same as the demo)**
```powershell
docker compose up --build        # web on :3000, api on :5080, sql on :14333
ipconfig                         # PC IPv4
```
Open `http://<PC-IPv4>:3000`.

**If the page doesn't open:** allow the port in Windows Firewall once (administrator PowerShell):
```powershell
New-NetFirewallRule -DisplayName "Smart SIS LAN test" -Direction Inbound -Protocol TCP -LocalPort 5173,3000 -Action Allow -Profile Private
```
Remove it afterwards: `Remove-NetFirewallRule -DisplayName "Smart SIS LAN test"`. Make sure the Wi-Fi is a *Private* network,
and don't do this on a public network. Plain HTTP is fine here: nothing in the app needs a secure context.

## 2. Accounts (dev seed)
Student `3001`, instructor `2001`, admin `1001`; password in `docs/PROJECT.md` / the dev seed (`Pass@1234` on the e2e and load databases).

## 3. Checklist

Mark Pass / Fail. Write what you saw in Notes (screenshot file name if it fails).

| # | Area | Steps | Expected | Pass / Fail | Notes |
|---|---|---|---|---|---|
| 1 | Login | Sign in as the student with the right ID and password | Lands on the student dashboard | | |
| 2 | Login | Wrong password, then start typing | One message "Invalid University ID or password."; it clears when you type | | |
| 3 | Login | Tap the Password field on iPhone | Keyboard doesn't hide the Sign in button; page doesn't zoom in on focus | | |
| 4 | Login | Sign out, open `/student/schedule` | Goes back to login | | |
| 5 | Layout | Rotate the phone / resize the Mac window to a narrow width | No sideways scroll; menu button opens the drawer, Esc / tap outside closes it | | |
| 6 | Enroll | Course catalog: search, open a course, "Add to cart" | Button turns into "In Cart" | | |
| 7 | Enroll | Cart: tick sections, "Enroll in N sections" | Result lists each success and each refusal with its reason (for example a time conflict) | | |
| 8 | Enroll | Schedule page: tap the day tabs | Enrolled class shows on its day with the time; tabs scroll sideways on a phone | | |
| 9 | Enroll | During add/drop (admin sets the term): Drop with the confirm dialog; Swap from the cart | Dialog opens, Cancel keeps the course, confirm drops it; seat count goes back | | |
| 10 | Grades | Student > Grades | Courses with components, "Not graded", progress bar, GPA | | |
| 11 | Grades | Instructor > Grading: pick section and component, type a score (decimal point), Save, reload | Score is still there; a score above the max is refused | | |
| 12 | Attendance | Instructor > Attendance: section, session, date typed as DD/MM/YYYY, mark one absent, Submit | Saved message; a second submit for the same session is refused | | |
| 13 | Attendance | Student > Attendance | Course with Perfect / Warning / Critical, dates missed | | |
| 14 | Dates | Admin > Terms > New term: type dates in the DD/MM/YYYY fields, open the calendar | Calendar opens next to the field, picks fill the field, wrong days are refused | | |
| 15 | Chat | Student > Assistant: send a message | Reply (or the friendly "not available" message if the AI service is off); the chat scrolls and the Send button stays reachable above the keyboard | | |
| 16 | Support | Student > Support: new request with category, subject, message | Request appears in the list; admin reply shows up in the thread and in the bell | | |
| 17 | Finance | Student > Finance | Pending charge with amount and due date | | |
| 18 | Notifications | Tap the bell | List opens inside the screen; opening an item marks it read | | |
| 19 | Focus | Press Tab through the login form and a dialog (Mac: enable "Press Tab to highlight each item" in Safari settings) | Focus is visible and stays inside an open dialog | | |
| 20 | General | Back / forward buttons and a page refresh on a deep link (for example `/student/cart`) | Page reloads where you were (signed in) or goes to login if the session is gone | | |

## 4. Result

Passed ___ / 20. Failures (list the row numbers and what broke): __________

Report any failure as a bug with the device, Safari / iOS version, the row number and a screenshot.
