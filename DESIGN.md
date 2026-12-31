# UniWay Web design

UniWay helps students reduce uncertainty, compare exchange options and see the next useful application step. The current refinement follows the owner's **交換平台 UI/UX 優化** principles: reduce information anxiety, establish trust and simplify complex decisions.

## Scope

The owner approved a partial upgrade, based on PR #299:

| Surface | Design |
| --- | --- |
| School search (`#partners`, `#search`) and school details | Refined metro section |
| 我的申請 and its qualification, document, calendar, saved-school and writing tools | Signed-in member space (`member-space.css`) on the metro tokens |
| Deadline, budget, scholarship and guide tools | Refined metro section, open to everyone |
| Navigation, every page and width | One shared bar on the page's own background (`site-nav.css`, `site_nav.py`); see below |
| Home hero | Existing palette, centred slogan and rotating globe; no line or buttons under the slogan (owner, 2026-12-31), no exchange-plan card, no list of the 80 universities (that is `/schools`) |
| Rest of home, forum, school boards, feedback, profile | Existing live appearance |
| Server-rendered `/guides`, `/schools`, `/partners`, `/privacy`, `/terms` | Existing live appearance |

`syncSkin()` in `app.js` sets `html[data-skin="metro"]` from the **visible page**, including school detail and fallback routes. Every content rule in `metro.css` must use that attribute. The navigation bar is shared, so its rules must not depend on that attribute. Mobile's primary link is **找學校** within the upgraded sections; it returns to the original **交換指南** link on classic pages.

The full-site metro homepage proposal is archived in Git history at `bff878ea`; it is not the selected production direction. Do not reinstate it or restyle classic pages as part of this refinement.

The owner subsequently requested the limited home-hero changes above. Keep the suitcase mascot clear of the centred text, preserve the globe's reduced-motion and slow-renderer fallback, and leave the actual 我的申請 workflow intact.

## Tokens and hierarchy

`metro.css` owns the scoped tokens and maps legacy `--uw-*` / `--glass-*` names only on upgraded pages. Edit the existing definitions rather than appending another stylesheet.

| Role | Light | Dark |
| --- | --- | --- |
| Page / card | `#ffffff` | `#11151c` |
| Subtle surface | `#f3f4f6` | `#1a2029` |
| Primary text | `#1a1d23` | `#eef0f4` |
| Secondary text | `#2b303a` | `#b9c0cc` |
| Divider | `#d6dae1` | `#2f3846` |
| Input boundary | `#8d95a3` | `#5d6879` |
| Primary action | `#165cb4`, white text | `#8bbcff`, `#11151c` text |

Keep the existing region colours on the globe. Each of the 80 home universities has a colour of its own (`SCHOOL_BADGES` in `app.js`, repeated as `--school-tint` in `index.html`; `tests/test_school_marks.py` checks that they differ and that white initials stay readable). Region and school colours must not compete with the primary action or imply eligibility.

- Fonts: self-hosted Poppins for Latin and GenJyuu Gothic for Chinese, with the existing fallbacks.
- Use the available 400, 500 and 700 weights. Page headings are 700, `clamp(28px, 2.5vw, 36px)`, line-height 1.3.
- Each visible top-level page has a level-one heading. Section headings are subordinate.
- Body and editable controls use 16px or larger. Labels use 13px or larger where space allows. Long descriptions use line-height 1.75.
- Upgraded content shares a 1280px maximum width, 24px side gutters, and 16px gutters on phones. Nested tools fill their parent rather than introducing another page margin.
- Use 1px dividers and 12px control corners. Stronger boundaries belong to inputs and focus, not every panel.
- Primary controls are at least 48px high. Keyboard focus remains a visible 3px outline. Native checkbox/radio semantics must be preserved.
- Search has one clear primary action. Labels and controls stay grouped; secondary sorting and view controls are quieter.
- **Long text never shares a row of narrow columns** (owner, 2026-12-30: 字都擠在一起). In the facts of a school page, facts up to about 18 Chinese characters stand side by side and fill their row; anything longer takes the full width, its label on the left and one line for each statement. `renderPrimaryFacts()` sorts them by the length of the text, so a new fact needs no rule of its own. On a phone every fact is a row.
- Hide the redundant Back control only on the top-level search and 我的申請 screens. School detail and nested tools retain a return route.

## Trust and states

A matching preference, a checked source or an available guide is **not** a passed qualification requirement. Never derive a qualification fraction from `match.reasons.length`.

School details distinguish:

| State | Display |
| --- | --- |
| No student conditions | Neutral invitation to fill conditions; browsing remains available |
| Known conditions match | 已知條件初步相符, with the school's final decision boundary |
| Missing or uncertain information | 資格待確認, with a specific missing fact |
| Known mismatch | 目前條件不符, with the mismatch reason |
| Availability blocks applying | The catalogue's actual availability label and reason |

Availability takes precedence over matching. Preserve the catalogue wording: a zero quota, an expired round and reference-only data are different facts. The UI continues to use the existing matching and availability functions; it does not replace the policy engine or establish official admission eligibility.

Do not invent ratings, deadlines, admission outcomes or confirmation of unpublished requirements. Personal preparation progress is not school acceptance. Keep official-source links and uncertainty explanations visible.

## Verification

Check desktop and mobile, light and dark, signed out and a synthetic signed-in account. Exercise school search, details, saved schools, 我的申請, tasks and history navigation. Confirm classic content keeps its own skin after returning from an upgraded page.

Browser tests await `appReady`, the real bootstrap promise, instead of global network idleness. Campus images, maps and periodic requests can continue after the application is usable. A boot rejection remains a test failure.

Keep the existing static-asset version checks: any changed versioned CSS or JavaScript needs a new `?v=` and an updated `tests/static_asset_versions.json`.

The repository still loads legacy stylesheets for classic pages. This scoped refinement does not claim to have removed that legacy dependency.

## 我的申請 structure (2026-11-17)

One page answers "what do I do now, and what is left": **總覽** holds the single next step, the next confirmed deadline and the whole checklist. **時程** holds dates. **我的待辦** holds the student's own tasks. **計畫比較** appears only when there is more than one active plan. The old `view=progress` address opens 總覽.

- One number for progress, in the plan header. Do not repeat it in cards, tabs or summaries.
- A step asks for one action. No second confirmation for what the button already says, and no screen between finishing a step and returning to 總覽 (the toast carries "撤銷").
- The rule checks are one step, **申請資格**: every rule and its result in one list, one form for the missing data, one confirmation (with undo). A rule the system judged as met needs no click. A rule that still lacks the student's data (for example, an unattempted language test) keeps the step open and never counts as done, while saving the already-known fields lets "現在做這件事" move on to the next preparation step without blocking progress.
- Personal to-dos belong to **時程** and **我的待辦**; **總覽** stays focused on the plan checklist without a quick-add box.
- Plan settings (母校、學期、目標) are shown in the plan selector, not as checklist rows.
- Notes are optional. Marking a step done is what completes it.
- Explanatory helper text is removed rather than shrunk and greyed. What stays is text the student needs to act (errors, warnings, official-source links) and one line stating that personal progress is not the school's decision.

## Navigation and the member space (2026-12-29)

The owner asked for fewer entries, one personal space, and a bar like the one they shared: a capsule of links in the middle, wide panels, one highlighted action on the right.

- **The bar floats.** At the top of a page it has no ground: logo, capsule and buttons stand on the page itself, inside a 1320px column (the pages' own 1280px with a little to spare). Once the page moves, one capsule of frosted glass (`--bar-glass`) appears around them, clear of the top and of both sides, and the small capsule in the middle loses its outline. The parts keep their place; only the glass fades in. The page stays visible and usable beyond both ends. The glass is a tint of the page below it, never a colour of its own. In the member space the capsule crosses both the frame and the light panel, so there it is a solid, slightly lighter shade of the frame. Server-written pages do the same.
- **The sign-in page of 我的申請 stands in rising light.** The owner chose React Bits' Gradient ASCII for it: `gradient-ascii.js`, fetched when a visitor who is not signed in opens the page or points at something that leads to it, drawn over the full height of the page. Crest after crest of blue light climbs from the bottom edge to the top (owner, 2026-12-30: movement on the whole page, not only above the words). The words stand in the exact middle of the screen and the four links at its foot (owner, 2026-12-31); a window under 765px high, or a phone, lets them follow the links instead. It stays dim behind the words, which the page measures and passes to the drawing. White text in both themes, and the glass is there from the start because the top is bright. Without WebGL 2, or without a graphics card to draw it, a CSS gradient takes its place; a slow device gets fewer pixels, then one still picture; with reduced motion it is one still picture; it rests while the sign-in window is open. While the account is being checked the page stays plain. It must be there at once (owner, 2026-12-30): the CSS gradient stands from the first moment, the drawing opens over it in 0.7 s, and nothing waits for the rest of the app. 登入 in the bar leads to this page, where it opens the form, and the page has no 返回 and no school switcher: signing in is the one thing to do there. The motion is large on purpose (owner, same day). The words keep at least 5:1 against it at every moment; on a phone the light gets its own 30% of the first screen above them.
- **The capsule is public.** 首頁, 學校搜尋, 論壇, 工具 and 指南 work without an account. 工具 holds the credit map, the free tools, the public data, the university pages and 用戶評價; 指南 shows the four newest articles, taken from `seo_articles.py`. The card of the credit map carries the owner's picture of a map (`assets/nav/credit-map.webp`) without the words that were drawn in it: they are real text in the same place, so they stay sharp and can be read out. A new public page goes into one of the two menus, not into the bar.
- **Every fact appears once in the member space** (owner, 2026-12-30: "太多太複雜"). The plan's name is the page title, progress is the one number beside the tabs, and one card holds the step to do now with the next official deadline and the next three dates of the student's calendar. The checklist follows. No counters, rings, bars per stage, filters or cards that repeat another page of the menu.
- **申請文件 is a list to fill in** (owner, 2026-12-30: "這邊也好複雜"). In order: one card with 申請設定 and 共用資料 as two lines, the documents with one 填寫 button each, the print packet beside them, then the school's own list. The settings fold to one line once a target school is known, and the latest plan supplies it. One stage is open at a time; the school's list starts closed. Writing advice stands under 怎麼寫 of the field it is about, and the partner lookup is a closed line on the study plan form. No step guide, hub or second copy of a form on this page.
- **The side menu folds like YouTube's** (owner, 2026-12-31). From 1024px the bar of the member space starts with ☰, over the menu's column of icons; it folds the menu from 212px to one 62px column of icons and gives the page the other 150px. Rows keep their height and icons their place, so only the width moves (180ms). Folded, a name shows beside its icon on hover and keyboard focus, and every link keeps its text for screen readers. The choice is kept on the device (`uniway-member-rail`), not in the account. Below 1024px the menu is a drop-down and has no fold.
- **The student's conditions come first** (owner, 2026-12-31: "是不是要放在一個大家一進來我的申請就要填的"). While there is no plan, 總覽 is `first-steps.js`: three short questions (系所與學制, 國家與學期, 成績與語言), one at a time, with the number of schools left beside them, because recommendations, eligibility and the school pages all depend on these answers. Only the college and the level are required. Every answer is saved at once, and a student who already has them never sees the questions again: they are one line with 修改, and the page lists the schools that fit, each with 開始準備. 我已有目標 and 先逛全部學校 pass the questions over. Where a home school has no places open or published yet, the conditions alone decide and every school carries its state; the page never stops at 0.
- **One set of conditions.** `applyStudentConditions` is the only way a page saves them. 推薦學校 shows them as the same line above the results, which appear without a second press; the full form opens from 修改. The fields of the three questions are read from that form, so a school's own rules (GPA, rank, JLPT) are written once.
- **An account that already has a plan is asked too** (owner, 2026-12-31: "舊的帳號沒辦法填寫這個條件"). 總覽 opens on the same three questions, with college, department, level and term filled in from the plan; 之後再填，先看計畫 leaves one highlighted line with 填寫 above the plan, and the choice is kept on the device (`uniway-conditions-later`). Whoever comes back from a step of the plan is not interrupted: the line is enough there. Once answered, the conditions are one line with 修改 above every plan. The plan itself is never changed by them.
- **A plan can be deleted** (owner, 2026-12-31: "要怎麼把計畫刪除"). 刪除計畫 is the last, red entry of ⋯, and 刪除 stands beside 復原 in the list of archived plans. One question names the plan and says what goes (progress, tasks, what was typed) and what stays (files, favourites, conditions); there is no 復原 after it. 封存 stays the way to put a plan aside.
- **The order is 我的條件, 選學校, 準備申請, 放榜之後.** The line above the first steps says so, and the side menu follows it.
- **The side menu has five entries:** 總覽, 收藏與選校, 申請文件, 日曆與費用, 放榜之後 (落地生存包 and 落選復活計畫 are its two tabs). There is no school button (owner, 2026-12-31: "不要再有選擇學校了"): these pages always use the account's own school, also after another school was opened in 學校搜尋 or by a shared link; the school is changed on the home page, in 學校搜尋 or in the account settings. The account is in the bar, not in the menu. On every page but 總覽, 返回 is the quiet last line of the menu (on a phone, the arrow at the start of the row). A page's tabs never lead to another entry of the menu.
- **The frame is lit blue** (owner, 2026-12-31, with a picture: "想要用成這一種比較科技感的藍色"). Royal blue comes from the top left, falls to deep navy, and violet light with thin arcs rises from the foot of the menu. One paint on `<html>` that stands still while the page moves (`member-space.css`, darker in the dark theme), so the bar, the menu and the foot of the page share it; `--frame` is its plain colour. The chosen entry and the panel stay one flat colour and one shape: the two curves are solid pieces cut with `clip-path` that overlap both by 1px, because shadows and gradients on them leave hairlines at 110–150% zoom. Keep 46px or more (corner plus curve) between the top of the panel and the first entry.
- **我的申請 is personal.** It is the one highlighted button. Everything in `MEMBER_PAGES` (`app.js`) needs an account; without one the page explains what is inside and offers to sign in, then continues to the page that was asked for.
- **The app and the server-written pages share the bar.** `index.html` and `site_nav.reading_header()` hold the same entries in the same order; `tests/test_site_nav.py` fails when they differ.
- **There is no 交換服務 page.** Each service sits next to the task it helps with: credit map in 工具, document check in 申請文件, mentors in 論壇, second-hand market in 論壇, 落地生存包 and 落選復活計畫 in the member space. `/services` redirects home, `/oia` is the page for international offices.
- **The dashboard shows only the account's own data.** An empty chart says what will fill it. No sample numbers.
- Menus open on hover, click, Enter and Space; Escape closes them and returns focus. At 900px and below they are plain lists in the drawer.
