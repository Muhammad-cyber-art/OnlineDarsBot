# Frontend UI

## Theme and layout

The temporary brand palette is `#0D111C` (background) and `#45C4B0`
(accent). Edit the semantic tokens in `src/styles/base.css` to change it.
Gold, blue and red communicate unavailable hand raising, teacher roles and
destructive actions; these states also have labels and icons.

- `main.jsx`: authentication, session and application navigation.
- `Dashboard.jsx`: sign-in, classroom search, creation, invitations and recordings.
- `ui/`: application shell, consistent SVG icons, notifications, empty/loading
  states and a native modal with keyboard focus handling.
- `LiveClassroom.jsx`: lazy loading boundary for the LiveKit interface.
- `Classroom.jsx`: existing classroom operations and live/materials/management tabs.
- `room/`: header, active speaker, real-time presence, searchable participant list
  and fixed bottom actions.
- `styles/`: shared tokens, dashboard, classroom, management and responsive styles.

Presence comes from the connected LiveKit room, not membership records. An
unconnected room shows an unknown online count. Microphone permissions and
actual muted/speaking states remain distinct. Waveform levels use the SDK's
audio level; the idle state does not simulate speech.

The presence provider isolates audio activity from recording and management
state. Lists above 80 members render a window of 13 rows with scroll overscan,
retaining server order. Materials and management mount on first visit, then
remain mounted to preserve selected files and form values. Screen/audio tracks
remain mounted when changing tabs. All event listeners and sampling timers have
cleanup functions.

The mobile layout orders the header, speaker, participant search/list and media
controls in one column. Desktop uses separate media and participant columns.
The fixed action bar reserves space in the document and respects device safe
areas. Reduced-motion preferences disable animations. Tabs support arrow keys,
Home and End; the native confirmation dialog handles focus and Escape.

## Chat, hand raising and speaking queue

These features use persistent, authenticated room-scoped backend APIs:
`GET /activity`, `POST /hand`, `POST /queue`, `GET|POST /chat` and
`POST /chat/read`, under `/api/rooms/UUID`.

Students and admins may raise/lower their hands. The teacher's hand action opens
queue management. The server serializes mutations with a room row lock and owns
FIFO ordering; duplicate raises keep the original position. The queue survives
reconnection. Kicked/inactive users are excluded. Managers can dismiss a hand,
clear pending hands, give the next person the floor and explicitly finish their
turn. Finishing revokes only a microphone permission granted temporarily by the
queue; existing/manual grants remain intact. A failed SFU permission update does
not consume the hand. The microphone never starts capturing automatically.

Chat is plain text (2,000 characters, 20 sends/minute/user). UUID submission IDs
make retries idempotent. The server retains the latest 1,000 messages per room,
serves 50 at a time and stores monotonic per-member read cursors. The browser
keeps at most 500 loaded messages. Own messages do not increment unread counts.
Reading is acknowledged only while the chat is visible and scrolled to the end.
Ended lessons retain readable chat history while blocking new messages/hands.
Ending clears hands and temporary microphone grants; reopening keeps them clear.

Only the server publishes LiveKit invalidations on `classroom.activity.v1` after
commit. Clients ignore participant-originated invalidations and reload authorized
HTTP state. Browser data-publishing permissions remain denied. Reconnect/focus
also reconcile state. A visible tab checks every 15 seconds when RTC is connected
or 5 seconds without RTC; hidden tabs pause these checks. This recovers dropped
events and supports room chat before joining audio. Server event delivery is
best effort and never determines whether chat/hand persistence succeeds.

Apply backend migration `0005` before running this frontend. The public gateway
allowlist includes all interaction endpoints. For production use the normal
Compose migration job and deploy the new backend, gateway and frontend together.

## Verification

Run `npm test` and `npm run build` in this directory. UI tests render real JSX,
including the complete disconnected classroom with a LiveKit context. They cover
truthful presence, queue/chat permissions, Unicode initials, filtering and bounded
rendering of a 2,000-member roster. Existing media, authentication, recording,
storage and upload tests remain in place.

Interactive visual checks at 320, 375, 768, 1024 and 1280 pixels, real-device
capture and live multi-user audio remain required. The available Browser runtime
could not start because of a Windows sandbox ACL failure during this redesign;
server rendering and a successful build do not substitute for those checks.

## Changed files

Updated `src/main.jsx`, `src/style.css`, `index.html`, `src/TelegramLogin.jsx`,
`src/CameraPanel.jsx` and `src/FileSharing.jsx`. The existing backend, API contracts,
media connection controller, recording engine, storage and upload policies were
kept intact.

Added `src/Dashboard.jsx`, `src/Classroom.jsx`, `src/LiveClassroom.jsx`,
`src/roomPresentation.js`, `src/ui/{AppShell,Icon,Feedback}.jsx`,
`src/room/{RoomHeader,ActiveSpeakerCard,ParticipantList,BottomNavigation,RoomPresence}.jsx`,
`src/room/useLiveRoster.js`, and `src/styles/{base,dashboard,room,panels,responsive}.css`.
Added `tests/roomPresentation.test.js` and `tests/roomUI.test.js`.
