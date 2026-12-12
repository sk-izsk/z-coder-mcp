# Android product and interaction design

## Current native direction — December 12

The user's latest preference is messaging-oriented glass styling with AMOLED-friendly dark mode. Reference modern messaging conventions and [Telegram's iOS glass update](https://telegram.org/blog/new-design-ai-summaries), with [Apple's custom-glass guidance](https://developer.apple.com/documentation/swiftui/applying-liquid-glass-to-custom-views). Z-Tube informed platform/build patterns and glass implementation details; its media layouts are not the chat layout reference.

Use glass primarily for navigation, connection panels, filters and the floating composer. Keep long messages and code on readable, mostly solid surfaces. Dark appearance uses a true-black page with near-black incoming bubbles and subdued blue outgoing bubbles; avoid animated bright wallpapers and stacked blur on each message. Android uses limited backdrop blur in chrome and translucent surfaces. iPad uses native Liquid Glass where supported and material/opaque fallbacks where needed; transparency and motion accessibility settings take priority.

The native iPad composer and compact iPhone conversation/keyboard have been exercised against real enrolled history. A focus issue in the glass composer was fixed with an explicit focus binding and a larger input target. The send control is solid rather than nesting another glass effect inside the composer. Physical Android/iPad contrast, font scaling, screen-reader and performance checks remain to be completed with device feedback.

## Design brief

Purpose: let a developer away from the desk understand what needs attention and respond to the right coding session with confidence.

Audience: one person using several local projects across the official Codex and Claude Code desktop apps. Most phone visits should take seconds; reading a plan or reviewing a command can take longer.

Direction: a quiet, compact communications tool. Open on the actual work. Use a prominent “Needs you” group, recognizable conversation rows, and persistent computer/project identity when taking action. Avoid a miniature IDE or analytics dashboard.

The distinctive element is a consistent request marker: requests needing input share a small amber leading marker in the inbox and conversation, paired with explicit text. It carries meaning and helps the user track an interruption without turning every message into an alert card.

## Skills consulted and how they influenced the design

Installed instructions read:

- [UI/UX Pro Max](/Users/izsk/.codex/skills/ui-ux-pro-max/SKILL.md): native touch targets, semantic colors, contrast, text scaling, navigation, safe areas, and feedback.
- [Frontend Design](/Users/izsk/.agents/skills/frontend-design/SKILL.md): deliberate hierarchy, restraint, useful copy, and content-based layout.
- [Frontend Design Direction](/Users/izsk/.codex/plugins/cache/ecc/ecc/2.2.3/skills/frontend-design-direction/SKILL.md): screen contracts, partial/error states, and rendered verification.
- [Android Clean Architecture](/Users/izsk/.codex/plugins/cache/ecc/ecc/2.2.3/skills/android-clean-architecture/SKILL.md): separating domain actions from UI and persistence.

UI/UX Pro Max searches were run locally. The first design-system query, `developer messaging mobile companion`, returned a desktop table/app-shell pattern. A narrower retry, `messaging productivity mobile`, returned a marketing/demo layout. Neither was accepted as the application's structure. Flat surfaces and semantic color guidance were useful; the actual phone layout below is a tailored proposal.

A notification-fatigue search returned no match; its retry returned toast guidance, which does not address Android push notifications. The notification policy here comes from the product requirement and the [Android/FCM considerations in the plan](PLAN.md), not a claimed database match. No unverified generated design system was persisted.

## Information architecture

Three bottom destinations: **Inbox**, **Projects**, and **Devices**. Settings are available from Devices. Search and provider filters live within Inbox/Projects. Avoid a separate destination for every provider.

Inbox contains Needs you, Working, and Recent sections. Needs you sorts unresolved requests by arrival, with errors that require intervention visible nearby. Keep rows stable while the user is interacting; do not move a button underneath a finger when another event arrives.

Projects groups sessions under repository/workspace, retaining worktree and computer identity. Devices handles pairing, last seen, notification status, connection testing, and revocation. The first release pairs one computer, while the model avoids assuming that project names are globally unique.

The chat view has one readable timeline. Assistant text is the primary content; tool calls collapse into concise rows that can expand. Code blocks can scroll horizontally or wrap on request; the overall screen never scrolls sideways. Do not show decorative charts, token meters, or a fake “72% done” indicator.

## Three core wireframes

Illustrative content below is fictional. These are planning wireframes, not screenshots of a working app.

```text
┌────────────────────────────────────┐
│ Inbox                    Search    │
│ Mac connected                      │
│                                    │
│ All      Codex      Claude         │
│                                    │
│ Needs you                      2   │
│ │ Shop API                         │
│ │ Claude · Add password reset      │
│ │ Which expiry time should I use?  │
│ │ Answer needed · 2 min ago        │
│                                    │
│ │ Notes app                        │
│ │ Codex · Fix sync                  │
│ │ Permission to run a command      │
│ │ Review needed · Just now         │
│                                    │
│ Working                            │
│ Portfolio                          │
│ Codex · Running tests              │
│                                    │
│ Inbox       Projects       Devices │
└────────────────────────────────────┘
```

```text
┌────────────────────────────────────┐
│ Back   Shop API              More  │
│ Claude · Mac · feature/reset       │
│                                    │
│ You                                │
│ Add password reset to the API.     │
│                                    │
│ Claude                             │
│ The endpoint is ready. I need an   │
│ expiry time for reset links.       │
│                                    │
│ │ Answer needed                    │
│ │ Which expiry time should I use?  │
│ │ ( ) 15 minutes                   │
│ │ ( ) 1 hour                       │
│ │ [Write another answer…        ]  │
│ │ [Send answer                  ]  │
│                                    │
│ Earlier activity: 4 tool calls     │
└────────────────────────────────────┘
```

```text
┌────────────────────────────────────┐
│ Back            Review permission │
│ Notes app · Codex · Mac            │
│                                    │
│ Run command                        │
│ npm test -- --runInBand             │
│                                    │
│ Working folder                     │
│ /Projects/notes-app                │
│                                    │
│ Agent's reason                     │
│ Check the sync fix against tests.  │
│                                    │
│ Requested access                   │
│ [Exact provider-supplied scope]    │
│                                    │
│ [Reject]          [Allow once]     │
│                                    │
│ Only this request will be answered.│
└────────────────────────────────────┘
```

A permission page renders the complete command and scope, with expansion for long content. Labels such as “safe” must not be invented from the command name. If only a network destination is supplied, show that destination instead of fabricating a command preview.

## Core flows

**Pair:** open app → Add computer → scan the host QR → verify computer → connect → request notification permission → send a test alert → open Inbox. Explain failures inline and preserve progress. Provide a copy/paste pairing alternative for users who cannot use the camera.

**Answer:** tap alert → fetch the latest request → show question and context → choose/type → Send answer → show Sending → show Answer received only after authoritative confirmation. Keep free-text answers available alongside options when the provider allows them. Multi-question requests retain partially entered answers and report validation errors beside the relevant question.

**Approve:** tap alert → open the full request → review identity, operation, scope, and reason → Allow once or Reject → wait for provider resolution. Avoid approval from a lock-screen quick action in v1. Never preselect approval or hide rejection behind an overflow menu.

**Continue chat:** open session → type in a persistent composer → send only when supported. If busy, show the actual supported behavior: send now, queue, or wait. Preserve drafts across navigation and connectivity changes. A pending approval's decision controls remain separate from the general chat composer.

**Reconnect:** show cached history immediately with last-sync time → reconnect → reconcile requests → fetch missing events → remove stale status. Drafts stay editable offline; approvals cannot be queued while disconnected. An old cached question may be drafted but must be revalidated before sending.

## Visual system proposal

Use native Material controls and one consistent vector icon family. Provider names are text labels initially; branding artwork is unnecessary for the prototype. System sans-serif text is a deliberate choice for Android familiarity and font scaling; use a bundled or platform monospace face only for code/commands.

| Token | Light | Dark | Usage |
| --- | --- | --- | --- |
| Background | `#F7F8FA` | `#151B23` | Screen |
| Surface | `#FFFFFF` | `#202936` | Request region/dialog |
| Primary text | `#1B2533` | `#E6EDF5` | Messages and headings |
| Secondary text | `#526173` | `#B4C0CF` | Provider, timestamp, last seen |
| Action | `#245C9C` | `#A9C7FF` | Links, selected controls, primary buttons |
| On action | `#FFFFFF` | `#17202A` | Filled button text |
| Attention | `#8A4B00` | `#FFC56E` | Needs-answer marker plus label |
| Failure | `#B42318` | `#FFB4AB` | Error text plus icon |
| Success | `#176B43` | `#91D5AC` | Confirmed/completed text plus icon |

These are proposed semantic pairs, not a claim that every future rendered state passes contrast. Follow the system light/dark preference and offer a manual override. Use no glowing text, gradient backgrounds, translucent glass, or provider-colored chat walls.

A local contrast calculation checked the six proposed text/status colors against both surfaces in each theme, plus each filled button pair. The minimum was 5.96:1 in light mode and 7.95:1 in dark mode. This validates those solid-color pairs only; composed, disabled, focused, and rendered states still require inspection.

Typography: 22sp screen title, 16sp conversation/row body, 14sp supporting labels, 13–14sp code where comfortable. All content scales with the system. Use 4/8dp spacing, 16dp phone gutters, 8dp minimum separation between neighboring action targets, and at least 48dp touch targets. Android's accessibility documentation supports the 48dp target baseline. [Compose accessibility defaults](https://developer.android.com/develop/ui/compose/accessibility/api-defaults)

Prefer list rows with dividers for sessions. Use a contained surface only where an actionable request needs grouping. Buttons stay within thumb reach, with insets for the keyboard and system navigation. On a tablet use a list/detail layout and limit message width to approximately 70 characters.

Use short, platform-consistent press and navigation feedback. Motion clarifies an expansion or a resolved request; it does not animate every streamed token. Respect reduced motion, avoid indefinite decorative pulsing, and do not reorder the viewport during a selection.

## State contract

| State | Trigger | Visible feedback | Useful next action |
| --- | --- | --- | --- |
| Loading | First connection/history page | Stable rows/skeleton; connection label | Cancel/back where applicable |
| Empty | Paired, no visible sessions | “No connected coding sessions yet” | Check connection/setup guidance |
| Error | Fetch or command rejected | Specific inline reason; preserve draft | Retry if safe, view details |
| Partial | History gap/unsupported item | “Some activity isn't available” | Refresh/details; retain readable content |
| Success | Provider confirms answer | “Answer received”; resolved state remains in timeline | Continue chat |
| Permission | Notifications disabled or pairing incomplete | Explain access needed for that feature | Open settings or finish pairing |
| Offline | Host/phone connection lost | Last seen and cached-state label | Reconnect; keep drafting |
| Read-only | Adapter cannot submit | “Replies aren't available for this session” | Read history; view connection details |
| Stale request | Already resolved/expired | Show who resolved it if known; disable decisions | Return to current conversation |
| Unknown delivery | Dispatch acknowledgement lost | “Delivery not confirmed” | Check refreshed conversation before resending |
| Provider changed | Version/protocol no longer supported | “Connection needs an update” | Open compatibility diagnostics |

No failed or unknown command should be reduced to a disappearing toast. A transient confirmation may use a snackbar, but the persistent timeline/receipt remains the source of truth.

## Accessibility and testing contract

Target widths: 360dp small phone, 412dp large phone, and 840dp tablet, plus phone landscape and split-window configurations. Validate 100%, 150%, and 200% text scaling, long project names, long commands, multi-question forms, keyboard-open state, and histories with thousands of items.

Use native roles, labels, selected/disabled states, sensible TalkBack order, visible keyboard focus, and logical Back navigation. Do not announce every streaming token; announce a meaningful completed message or new request without stealing focus. Color never carries state alone. Provide visible alternatives to gesture-only actions.

Verify primary and secondary text contrast of at least 4.5:1 and meaningful control/icon contrast of at least 3:1 in both themes. Keep approval context reachable at large text sizes without overlapping action buttons. Test screen-reader operation on a physical device, not only screenshots.

During implementation, capture each screen/state at target viewports, record real observations and artifacts, and use the Frontend Design Direction evidence checker where applicable to a rendered prototype. Native Android accessibility tests remain necessary. The planning wireframes have not passed a rendered UI finish gate; no screenshot or test evidence is claimed here.
