
## Frontend evaluation

The review covers the splash, homepage, and the chat workflow by inspecting the implemented markup, styles, and interaction logic. It is an expert review. Screen-reader behavior and visual layouts on physical devices remain unverified.

The design follows Damir Sokolovsky's [Unslop](https://github.com/heydamir/unslop) approach. The original feature grid and prototype copy competed with the action to start chatting. The redesign gives the outfit palette the strongest colours, uses the same warm neutrals and typography across pages, and ties the opening motion to a wardrobe opening and an outfit reel settling on a coordinated look.

### Nielsen's 10 usability heuristics

| Heuristic | Assessment |
| --- | --- |
| Visibility of system status | The chat shows a typing indicator and announces when it is preparing a reply. |
| Match with the real world | Labels use clothing terms and prompts model how someone describes an outfit. |
| User control and freedom | Home and New Chat give clear exits. The timed intro has no manual skip control. Reset asks for confirmation. |
| Consistency and standards | Shared typography, buttons, focus styling, and standard links, forms, and selects. |
| Error prevention | Empty messages are blocked, input length is capped, and pending sends are protected against duplicate submission. |
| Recognition over recall | Suggested prompts and the context panel surface current options. The context panel is hidden at narrow widths. |
| Flexibility and efficiency | Repeat visitors in the same tab bypass the intro. Chips and the Enter key speed up chat. |
| Aesthetic and minimalist design | The homepage leads with an example palette and a single main call to action. |
| Recognize, diagnose, and recover from errors | Network errors use plain language and the message is restored for retry. |
| Help and documentation | The homepage explains the workflow and chat opens with a concrete example. |

### Shneiderman's eight golden rules

| Rule | Assessment |
| --- | --- |
| Strive for consistency | The three routes share a visual identity and standard control behavior. |
| Seek universal usability | Responsive layouts, reduced motion, labels, skip links, and visible focus support several interaction needs. Assistive technology testing remains open. |
| Offer informative feedback | Waiting, failures, replies, and recommendations have distinct presentations. |
| Design dialogs to yield closure | Each send ends with a recommendation, follow-up question, or recoverable error. Reset returns the user to starter suggestions. |
| Prevent errors | The composer and reset control are disabled during requests, and reset requires confirmation. |
| Permit easy reversal | Cancel preserves a conversation before reset. After confirmation the reset is permanent. |
| Keep users in control | The intro fades automatically after 2.4 seconds and is bypassed with reduced motion enabled. Users decide when to send, refine, or start a new chat. |
| Reduce short-term memory load | Example prompts, named colours, and remembered context externalize the task state. |

### Gerhardt-Powals' cognitive engineering principles

| Principle | Assessment |
| --- | --- |
| Automate unwanted workload | The app computes the palette and carries context across turns. |
| Reduce uncertainty | The homepage previews the output. Waiting and errors are described in the chat. |
| Fuse data | An outfit card brings colours and garment suggestions together. |
| Present new information with meaningful aids | The illustrated outfit reel settles on a labelled combination of a blouse, skirt, bag and flats. |
| Use names related to function | Open chat, Send, Occasion, and New Chat describe their functions directly. |
| Group data consistently | Preferences, conversation, suggested messages, and composition have distinct areas. |
| Limit data-driven tasks | Main navigation is compact and secondary detail sits below the primary action. |
| Display only needed information | Prototype and stack copy have been removed from the core workflow. |
| Provide multiple coding where appropriate | Swatches use both visible colour and text labels. |
| Practice judicious redundancy | The recommendation appears in prose and as a structured card for scanning. |

### WAVE accessibility status

The [WAVE website](https://wave.webaim.org/) was reachable, but the local SmartStyle server has no public address that the hosted scanner can fetch. No WAVE score or error count was obtained. [WebAIM's browser extension](https://wave.webaim.org/extension/) supports locally served pages and rendered chat content. The splash requires an inspection with its navigation timer paused.

The markup review checked page titles, document language, landmarks, skip links, the input accessible name, visible keyboard focus, chat status announcements, named swatches, and the reduced-motion preference. WAVE results and keyboard and screen-reader testing on a rendered page remain open.
