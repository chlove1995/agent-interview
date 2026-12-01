# Modern interview UI

`StudyApp.vue` is the responsive presentation shell for phones, tablets and desktops. It receives the existing App state and API-backed question list; no mock dataset is used. `StudyQuestion.vue` retains the existing authorized note API and emits progress changes to App. `AppIcon.vue` and `RobotMascot.vue` are local vector visuals; no external image service is called.

Existing question directory and image import components are reused. Favorites are isolated by account ID in browser localStorage, like mastery status; they do not sync across devices. Reading memory stores stable question IDs and uses the existing key. Data arriving from the API is escaped, links require HTTPS, and notes remain behind the authenticated backend.

The reference design is adapted without fake system time, notification counts, ratings or likes. Copy answer is functional; AI robot is decorative. The fixed dock reserves bottom padding including safe-area inset. Reduced-motion and dark-mode variants are included.

Browser QA screenshots are saved under ignored `output/modern-*.png`. A dedicated local test account was used for real note persistence checks; no existing account data was modified. There is no TypeScript or typecheck script in this JavaScript project; production compilation and existing Node tests are used.
