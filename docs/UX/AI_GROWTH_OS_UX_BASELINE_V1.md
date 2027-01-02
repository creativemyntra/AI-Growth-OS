# AI Growth OS — Premium UX Baseline v1.0

**Design intent:** Calm, premium, focused and editorial. The product should feel like a high-quality personal operating workspace, not a generic LMS or gamified habit tracker.

## 1. Experience principles
- Outcome first: every screen makes the learner's next meaningful action obvious.
- Low cognitive load: prioritise today's learning and hide secondary complexity until needed.
- Evidence over decoration: charts explain what is measured and where the data came from.
- Premium restraint: disciplined typography, generous spacing, subtle surfaces, limited accent colour and purposeful motion.
- Accessibility: WCAG 2.2 AA target, keyboard-first interactions, visible focus and reduced-motion support.
- Responsive: desktop workspace first, excellent mobile experience for daily learning and review.

## 2. Visual system direction
- Light theme default with a warm neutral canvas, ink typography and one restrained indigo/teal accent family.
- Dark theme as a fully designed alternative, not an inverted afterthought.
- Typography: modern sans-serif for interface; optional editorial display face for major page titles.
- Layout: 12-column desktop grid, consistent spacing scale, 8px base rhythm, clear content widths.
- Components: cards only where grouping helps; use tables for dense tracking; avoid excessive gradients, glassmorphism and decorative charts.
- Motion: short, purposeful transitions; respect prefers-reduced-motion.

## 3. Primary navigation
- Today
- Goals
- Learning Paths
- Library
- Practice Lab
- Progress
- AI Coach

Settings and integrations sit in the profile/workspace menu.

## 4. Screen specifications
### Today dashboard
- Greeting and date/timezone.
- One primary next-session card with objective, duration, progress state and direct resume action.
- Weekly schedule with planned vs completed time.
- Current goal and nearest milestone.
- Continue learning and recently used resources.
- Small blocker/reflection area.
- No fabricated streaks or scores.

### Goals and roadmap
- Goal title, outcome statement, target date and status.
- Milestone timeline with evidence requirement and owner approval state.
- Roadmap view with dependencies and quarterly outcomes.
- Clearly label targets as proposed, planned or approved.

### Learning path
- Track → module → lesson hierarchy.
- Lesson objective, prerequisites, expected effort and mastery criteria.
- Status: not started, in progress, practiced, assessed, demonstrated.
- Show why a lesson contributes to a goal.

### Lesson and material reader
- Learning brief and outcomes at top.
- Structured lesson content with section navigation.
- Resource panel with source type, publisher, source date, last checked date, estimated reading time and access status.
- Tabs for Study Notes, Examples, Practice, Assessment and Evidence.
- Save note and resume position.
- Clearly distinguish original source content from AI-generated explanation.

### Resource library
- Search, filters and saved collections.
- Source badges: Official documentation, Academic/research, Course, Practitioner guide, AI-generated notes.
- Link status: Verified, unchecked, stale, inaccessible.
- No fake preview, source metadata or publication dates.

### Session tracker
- Planned duration and actual duration displayed separately.
- Start, pause/resume if supported, complete, defer and cancel.
- Completion asks for short reflection and optional evidence.
- AI cannot silently complete a session.

### AI Coach
- Conversation with visible lesson/goal context.
- Suggested actions: Explain concept, create practice, review my answer, find sources, plan next session, weekly review.
- Show tool actions and saved-record confirmations.
- Provide citations/links for researched claims.
- Clear retry and provider-unavailable states.

### Practice Lab
- Assignment brief, rubric, submission area, feedback and revision history.
- Link GitHub repository/commit/PR or document evidence.
- Human confirmation for accepted evidence.

### Progress and review
- Four separate panels: Activity, Knowledge, Capability, Goal Outcomes.
- Weekly and quarterly comparisons.
- Formula explanation and data freshness.
- Show gaps and next recommended action, not an opaque total score.

## 5. Interaction and state requirements
Every data-driven screen must define:
- Loading state with stable layout.
- First-use empty state with a helpful next action.
- No-results state.
- Error state with retry where safe.
- Stale/partial data state.
- Permission-denied state.
- Success confirmation for writes.
- Destructive action confirmation.

## 6. Component acceptance
- No dead buttons or decorative controls that imply functionality.
- All forms validate inline and announce errors accessibly.
- Tables support sorting/filtering only where useful.
- Charts include labels, units, accessible summaries and underlying data access.
- Focus order and escape behaviour are tested.
- Mobile navigation and tables have deliberate responsive behaviour.
- Contrast and text scaling meet accessibility target.
- Reduced motion is respected.

## 7. Prototype approval gate
Before feature implementation, review and approve:
1. Today dashboard.
2. Goal roadmap.
3. Learning path and lesson reader.
4. Resource library.
5. AI Coach.
6. Practice Lab.
7. Progress and review.

Each prototype must include loading, empty, error and populated states. UX approval is a formal Phase 1 gate.
