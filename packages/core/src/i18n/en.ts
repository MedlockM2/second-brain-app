/**
 * The reference catalogue.
 *
 * `en` is the app's development language and its fallback, and it is what the
 * `TranslationKey` type is derived from: a key that is not here cannot be
 * passed to `t`, and a key that is here has to be present in all ten other
 * catalogues. Keys are flat and dot-namespaced by the screen or component that
 * owns them, with `common.*` for the words that recur everywhere.
 *
 * Plural families are spelled out as `<base>.one` / `<base>.other` and read
 * through `tCount`, which picks the category with `Intl.PluralRules` — never by
 * gluing a count onto a fixed suffix. A catalogue whose language needs more
 * categories (Arabic has six) simply declares them alongside.
 */
export const en = {
  "artifactActions.longPressHint": "Double tap and hold to rename or delete this artifact",
  "artifactActions.moreA11y": "Actions for this artifact",
  "artifactActions.rename.title": "Rename this artifact",
  "artifactActions.rename.placeholder": "Artifact name",
  "artifactActions.renameFailed": "This artifact could not be renamed. Try again.",
  "artifactActions.deleteTitle": "Delete this artifact?",
  "artifactActions.deleteBody": "“{title}” will be deleted. Its sources will be kept. This cannot be undone.",
  "artifactActions.deleteFailed": "This artifact could not be deleted. Try again.",

  "budget.available": "{percent} available",
  "budget.reserved": "{percent} reserved for operations in progress",
  "budget.uses": "Imports, previews, translations, AI creations and chat use capacity. Reading, organising and opening existing results do not.",
  "budget.warning": "{percent} used. Capacity renews on {date}.",

  "budget.title": "Processing unavailable",
  "budget.exhausted": "This month’s capacity cannot cover this operation.",
  "budget.exhaustedUntil": "Capacity renews on {date}. Reading and organising remain available.",
  "budget.tooLarge": "This item exceeds the processing limit.",
  "budget.unavailable": "Processing is temporarily unavailable. Try again later.",
  "budget.suspended": "This service is paused for now. Your library stays available; try again later.",
  "budget.closed": "Beta processing access is closed.",

  "budget.consumed": "Capacity used",
  "budget.rule": "Settled usage only. Pending operations reserve capacity until their final cost is known. Reading and organising remain available.",
  "folders.untitled": "Untitled folder",
  "folders.duplicateTitle": "Name already used",
  "folders.duplicateMessage": "A folder already has this name here. Choose another name.",
  "folders.emptyName": "Enter a folder name.",
  // --- Words that belong to no single screen ---
  "common.ok": "OK",
  "common.yes": "Yes",
  "common.no": "No",
  "common.cancel": "Cancel",
  "common.retry": "Retry",
  "common.delete": "Delete",
  "common.save": "Save",
  "common.done": "Done",
  "common.close": "Close",
  "common.dismiss": "Dismiss",
  "common.loading": "Loading...",
  "common.continue": "Continue",
  "common.back": "Back",
  "common.error": "Error",
  "common.untitled": "Untitled",
  "common.somethingWentWrong": "Something went wrong",
  "common.itemCount.one": "{count} item",
  "common.itemCount.other": "{count} items",

  // --- Free trial notice ---
  "trial.badge": "Free Trial",
  "trial.lastDay": "Free Trial - last day",
  "trial.daysLeft.one": "Free Trial - {count} day left",
  "trial.daysLeft.other": "Free Trial - {count} days left",

  // --- Home tiles ---
  "home.tile.a11yFolder": "Folder {name}, {count}",
  "home.tile.a11yByCreator": "{title} by {creator}",

  // --- Minutes warning ---
  "quota.warning.trial":
    "You've used {percent}% of your free trial minutes.",
  "quota.warning.trialWithDate":
    "You've used {percent}% of your free trial minutes. They do not refill — your trial ends on {date}.",
  "quota.warning.monthly": "You've used {percent}% of this month's minutes.",
  "quota.warning.monthlyWithDate":
    "You've used {percent}% of this month's minutes. They reset on {date}.",
  "quota.seePlans": "See plans",
  "quota.dismissWarning": "Dismiss the minutes warning",

  // --- AI artifacts, shared between the media and folder scopes ---
  "artifacts.sourceCount.one": "{count} source",
  "artifacts.sourceCount.other": "{count} sources",
  "artifacts.status.generating": "Generating...",
  "artifacts.history.a11yRow": "{type}: {title}",
  // The AI tab's single list (task-534): the row of a generation in
  // progress, under `artifacts.status.generating`, and the row of a failed
  // one, which a tap relaunches.
  "artifacts.row.generatingMeta": "{type} · A few seconds · you can leave this screen",
  "artifacts.row.failed": "Generation failed",
  "artifacts.row.retry": "Retry",
  "artifacts.failure.sources": "The original sources are no longer readable. Create a new request after updating them.",
  "artifacts.failure.timeout": "Generation took too long. You can retry.",
  "artifacts.failure.invalid": "The generated response was unusable. You can retry.",
  "artifacts.failure.provider": "The generation provider is unavailable. Try again later.",
  "artifacts.row.a11yRetry": "{type}: retry generating",
  // --- Media type badges ---
  "mediaType.podcast": "PODCAST",
  "mediaType.article": "ARTICLE",
  "mediaType.video": "VIDEO",
  // The name of a platform format, not an adjective about duration: every
  // locale keeps "SHORT" (ja, zh and hi in their own script). "COURT", "KURZ"
  // or "BREVE" would be describing a length nobody calls a Short.
  "mediaType.short": "SHORT",
  // An Instagram photo post or carousel: the badge names what the source is — a
  // set of pictures — and never how it was read (task-385).
  "mediaType.imagePost": "PHOTOS",
  "mediaType.audio": "AUDIO",
  "mediaType.text": "TEXT",
  "mediaType.document": "DOC",
  "mediaType.link": "LINK",
  "mediaCard.a11yByCreator": "{title} by {creator}, {type}",
  "mediaCard.a11yFromDomain": "{title}, {type} from {domain}",
  "mediaCard.longPressHint":
    "Double tap and hold to move, rename or delete this source",

  // --- The failed-import marker, shared by the Library row and the Home tile ---
  // `a11yFailed` wraps whichever label the vignette already built, so the four
  // existing ones have no failed variant to keep in step.
  "mediaStatus.failedBadge": "FAILED",
  "mediaStatus.a11yFailed": "{label}. Import failed.",
  // --- The still-processing state of a Home tile (task-402) ---
  // Sentence case, unlike `failedBadge`: the retained mockup variant carries no
  // badge at all and prints this in the tile's own subtitle line, in the same
  // style the creator would have. `a11yProcessing` wraps the built label, like
  // `a11yFailed`, because the subtitle is not announced.
  "mediaStatus.processingSubtitle": "Processing",
  "mediaStatus.a11yProcessing": "{label}. Processing.",

  // --- Android notification channels (task-405) ---
  // The category label Android shows in the app's notification settings, which is
  // what the user reads when deciding what to mute. The Digest channel reuses the
  // tab's own name; this one names the event, because there is no screen called
  // after it. Never shown inside the app.
  //
  // Must keep saying what the notifications it carries say: the backend titles
  // them with this same string in each of the eleven languages
  // (`core/services/push_notification_copy.py`, `_MEDIA_READY_TITLE`), and a
  // channel labelled otherwise would make Android's settings name the category
  // differently from the notifications inside it (task-407). Change both together.
  "notifications.mediaReadyChannel": "Ready to deepen",

  // --- Actions on a media item: long press in Library, `…` on its own page ---
  "mediaActions.move.label": "Move",
  "mediaActions.newFolder.label": "New folder",
  "mediaActions.newFolder.moveFailed":
    "Folder \"{name}\" was created, but this source could not be moved into it.",
  "mediaActions.rename.label": "Rename",
  "mediaActions.delete.label": "Delete",
  // The header `…` of a media item's own page, which opens the two rows
  // below. Names what it acts on rather than saying "More": a screen reader
  // announces it out of the header, away from the title it belongs to.
  "mediaActions.moreA11y": "Actions for this source",
  "mediaActions.rename.title": "Rename this source",
  "mediaActions.rename.placeholder": "Source name",
  "mediaActions.renameFailed":
    "This source could not be renamed. Its name is unchanged.",
  "mediaActions.deleteTitle": "Delete this source?",
  "mediaActions.deleteBody":
    "“{title}” will be removed from your library. This cannot be undone.",
  "mediaActions.deleteFailed":
    "This source could not be deleted. It is still in your library.",

  // --- Actions on a folder: long press in Library, `…` on its own page ---
  // Two rows, no Move: reparenting a folder has no picker anywhere yet.
  "folderActions.longPressHint":
    "Double tap and hold to rename or delete this folder",
  "folderActions.rename.label": "Rename",
  "folderActions.delete.label": "Delete",
  // Same control on the header of a folder's page. Absent on the default
  // folder, whose rename and delete the backend both refuse.
  "folderActions.moreA11y": "Actions for this folder",
  "folderActions.rename.title": "Rename this folder",
  "folderActions.rename.placeholder": "Folder name",
  "folderActions.renameFailed":
    "This folder could not be renamed. Its name is unchanged.",
  "folderActions.deleteTitle": "Delete this folder?",
  // `{unsorted}` is the display label of the default folder, which the tile
  // itself shows: what the sources are about to land in, named the same way.
  "folderActions.deleteBody":
    "“{name}” will be deleted. Every source it holds moves to {unsorted} — none of them is deleted.",
  // Appended to the line above when the folder has a subtree, because that is
  // the part a tile showing one folder glyph cannot tell.
  "folderActions.deleteSubfolders.one":
    "Its {count} subfolder is deleted too, and the sources inside it move to {unsorted} as well.",
  "folderActions.deleteSubfolders.other":
    "Its {count} subfolders are deleted too, and the sources inside them move to {unsorted} as well.",
  "folderActions.deleteFailed":
    "This folder could not be deleted. It is still in your library.",

  // --- Add-source sheet ---
  "recording.entry": "Record an audio note",
  "recording.title": "Audio note",
  "recording.recording": "Recording",
  "recording.paused": "Paused",
  "recording.starting": "Preparing the microphone…",
  "recording.finished": "Ready to save",
  "recording.pause": "Pause recording",
  "recording.resume": "Resume recording",
  "recording.save": "Save recording",
  "recording.discardTitle": "Discard this recording?",
  "recording.discardBody": "If you leave, this recording will not be saved.",
  "recording.discard": "Discard",
  "recording.permission": "Allow microphone access in your device or browser settings, then try again.",
  "recording.error": "Recording is unavailable. Check your microphone and try again.",
  "recording.limit": "Record up to 1 hour. Saving starts the usual import and transcription.",
  "recording.limitReached": "Recording limit reached. You can save your note now.",
  "recording.interrupted": "Recording was interrupted. Save your note or resume when ready.",
  "recording.filename": "Audio note",
  "recording.settings": "Open settings",

  "addSource.title": "Add to your inbox",
  "addSource.enterUrl.label": "Paste a link",
  "addSource.enterUrl.description":
    "An article, a video or a podcast episode — anywhere on the web.",
  "addSource.importFile.label": "Import a file",
  "addSource.importFile.description":
    "A PDF, an Office document, an image or an audio file from your phone.",
  "addSource.importPhoto.label": "Import a photo",
  "addSource.importPhoto.description":
    "Pick a shot you already have in your gallery.",

  // --- Typing a link in (task-379) ---
  "addUrl.title": "Add a link",
  "addUrl.placeholder": "https://",
  "addUrl.hint":
    "Processing starts as soon as you add it. You pick the folder next.",
  "addUrl.submit": "Add",
  "addUrl.error.invalid":
    "No link found in what you typed. Paste a web address such as https://example.com/article.",

  // --- Social sign-in ---
  "auth.or": "or",
  "auth.continueWithGoogle": "Continue with Google",
  "auth.google.notCompleted":
    "Google sign-in was not completed. Please try again.",
  "auth.google.noGoogleAccount":
    "No Google account on this device. Add one in your device settings, then try again.",
  // Covers every way the flow can end without a usable sign-in, the missing
  // token included. What that token is, and that there is one, is our business:
  // the reader only needs to know the sign-in did not go through.
  "auth.google.failed":
    "Google sign-in could not be completed. Please try again.",
  "auth.apple.failed":
    "Sign in with Apple could not be completed. Please try again.",

  // --- Artifact tiles and panel ---
  "artifacts.type.summaryShort": "Summary",
  "artifacts.type.notes": "Learning notes",
  "artifacts.type.flashcards": "Flashcards",
  "artifacts.type.quiz": "Quiz",
  "artifacts.a11yGenerate": "Generate {label}",
  "artifacts.panel.generateHeading": "Generate",
  "artifacts.panel.retryA11y": "Retry loading generated content",
  // The "Personnaliser" screen asked before each generation (task-535): one
  // title and one prompt hint per format, the format's own options, and the
  // marker of the value a tap on Generate keeps.
  "artifacts.customize.title.summaryShort": "Customize the summary",
  "artifacts.customize.title.notes": "Customize the learning notes",
  "artifacts.customize.title.flashcards": "Customize the flashcards",
  "artifacts.customize.title.quiz": "Customize the quiz",
  "artifacts.customize.section.length": "Length",
  "artifacts.customize.section.cardCount": "Number of cards",
  "artifacts.customize.section.questionCount": "Number of questions",
  "artifacts.customize.section.difficulty": "Difficulty level",
  "artifacts.customize.section.prompt": "Prompt",
  "artifacts.customize.length.short": "Short",
  "artifacts.customize.length.medium": "Medium",
  "artifacts.customize.length.long": "Long",
  "artifacts.customize.count.fewer": "Fewer",
  "artifacts.customize.count.standard": "Standard",
  "artifacts.customize.count.more": "More",
  "artifacts.customize.difficulty.easy": "Easy",
  "artifacts.customize.difficulty.medium": "Medium",
  "artifacts.customize.difficulty.hard": "Hard",
  "artifacts.customize.defaultOption": "{label} (default)",
  "artifacts.customize.promptHint.summaryShort":
    "What should the summary focus on? Leave empty for a general summary.",
  "artifacts.customize.promptHint.notes": "What should the learning notes focus on?",
  "artifacts.customize.promptHint.flashcards": "What should the cards focus on?",
  "artifacts.customize.promptHint.quiz": "What should the quiz focus on?",
  "artifacts.customize.sources": "Sources",
  "artifacts.customize.language": "Language",
  "artifacts.customize.selectedSources": "{selected} of {total} selected",
  "artifacts.customize.selectAll": "Select all",
  "artifacts.customize.confirmSources": "Confirm · {count} sources",
  "artifacts.customize.sourcesFailed": "Sources could not be loaded. Please try again.",
  "artifacts.customize.generate": "Generate",
  // --- Durations and relative time ---
  "duration.minutes.one": "{count} min",
  "duration.minutes.other": "{count} min",
  "duration.hours.one": "{count} h",
  "duration.hours.other": "{count} h",
  "duration.hoursMinutes": "{hours} {minutes}",
  "time.justNow": "Just now",
  "time.minutesAgo.one": "{count}m ago",
  "time.minutesAgo.other": "{count}m ago",
  "time.hoursAgo.one": "{count}h ago",
  "time.hoursAgo.other": "{count}h ago",
  "time.yesterday": "Yesterday",
  "time.daysAgo.one": "{count}d ago",
  "time.daysAgo.other": "{count}d ago",

  // --- Subscription state ---
  "subscription.resetLabel.trialEnds": "FREE TRIAL ENDS",
  "subscription.resetLabel.resets": "RESETS",
  "subscription.resetLabel.ends": "ENDS",
  "subscription.resetLabel.periodEnds": "PERIOD ENDS",
  "subscription.status.paymentIssue": "Payment issue",
  "subscription.status.cancelled": "Cancelled",

  // --- Errors, worded from a code or a matched pattern ---
  "error.sessionExpired": "Your session has expired. Please sign in again.",
  "error.invalidCredentials": "Invalid email or password. Please try again.",
  "error.emailNotVerified":
    "Please verify your email address before signing in.",
  "error.emailAlreadyExists": "An account with this email already exists.",
  "error.invalidVerificationToken":
    "Invalid verification link. Please request a new one.",
  "error.userNotFound":
    "No account found with this email address. Please check the email or create a new account.",
  "error.notAuthorized": "You don't have permission to perform this action.",
  "error.notFound": "Content not found. Please try searching for something else.",
  "error.mediaNotFound": "This media item was not found or is no longer available.",
  "error.artifactNotFound": "This artifact was not found or is no longer available.",
  "error.invalidUrl": "This link is invalid. Please try another URL.",
  "error.unsupportedUrl":
    "This link isn't supported. Supported links: podcast episodes and shows (Spotify, Apple Podcasts, Deezer, RSS feeds), YouTube and TikTok videos, Instagram posts and reels, Facebook posts and videos, X posts, Reddit threads, web pages (articles, LinkedIn posts…), audio files.",
  "error.validation": "Please fill in all required fields.",
  "error.rateLimited": "Too many requests. Please wait a moment and try again.",
  "error.conflict":
    "This action conflicts with existing data. Please refresh and try again.",
  "error.badRequest": "Please check your input and try again.",
  "error.invalidEmail": "Please enter a valid email address.",
  "error.passwordTooShort": "Password must be at least 8 characters long.",
  "error.passwordsDoNotMatch": "Passwords do not match. Please try again.",
  "error.network": "Network error. Please check your connection and try again.",
  "error.timeout": "Request timed out. Please try again.",
  // The last resort of `getFriendlyErrorMessage`, and what `INTERNAL_ERROR` and
  // `UNKNOWN_ERROR` read as. It replaced "Error", which named the situation
  // without saying anything about it: a failure on our side is worth retrying,
  // and that is the only thing the reader can act on.
  "error.unexpected":
    "Something went wrong on our side. Please try again in a moment.",
  "error.outOfMinutes":
    "You're out of minutes for this period. Upgrade to keep importing audio and video.",

  // --- Why one import failed, worded from the job's `error_code` (task-359) ---
  // The API sends a stable code and no prose about the failure, so this block is
  // the only place it is put into words. Every `MediaFailureCode` maps to one of
  // these keys through `ERROR_CODE_MESSAGES`.
  "mediaError.mediaUnavailable": "This media is no longer available at its source.",
  "mediaError.geoRestricted": "This media isn't available in the region we import from.",
  "mediaError.ageRestricted": "This media is behind an age check we can't pass.",
  "mediaError.liveContentUnsupported": "Live content can't be imported. Try again once the recording is published.",
  "mediaError.noTranscribableMedia": "This link has no audio, video or captions to work from.",
  "mediaError.noTranscriptAvailable": "No transcript could be obtained for this media.",
  "mediaError.noSpeechDetected": "No speech was detected in this media.",
  "mediaError.mediaFileEmpty": "The file we received is empty. Try again with another file.",
  "mediaError.sourceAccessBlocked": "This site blocks our reader, so we can't read its pages yet.",
  "mediaError.postTextEmpty": "This post has no text to save.",
  "mediaError.notAnArticlePage": "This link doesn't lead to a readable article.",
  "mediaError.articleTextNotFound": "We couldn't read the text of this article.",
  "mediaError.documentParseFailed": "This document couldn't be read. Try another file or another format.",
  "mediaError.providerUnavailable": "The source couldn't be reached. Please try again later.",
  "mediaError.providerResultInvalid": "The import came back unusable. Please try again later.",
  "mediaError.providerRateLimited": "The source is limiting us right now. Please try again in a few minutes.",
  "mediaError.providerTimedOut": "The import took too long. Please try again.",
  "mediaError.serviceUnavailable": "Imports are temporarily unavailable. We're looking into it.",
  "mediaError.itemTooLong": "This item is longer than your plan allows in one import.",
  "mediaError.internal": "Something went wrong on our side. Please try importing this again.",

  // --- Asking us to support the source of a media we could not import ---
  // Shown under the failure message for the seven codes where "not supported yet"
  // is true (see `SOURCE_SUPPORT_REQUESTABLE_CODES`). The last two are not shown
  // on screen: they are the subject and the body of the report that gets filed.
  "sourceRequest.title": "This media source isn't supported yet.",
  "sourceRequest.intro": "If you'd like it to be one day:",
  "sourceRequest.action": "Request this source",
  "sourceRequest.actionA11y": "Ask us to support this media source",
  "sourceRequest.sending": "Sending...",
  "sourceRequest.sent": "Request sent. Thank you!",
  "sourceRequest.reportSubject": "Source support request",
  "sourceRequest.reportDescription":
    "Sent from the failure screen of a saved media: this person would like us to support its source.",

  // --- Quota refusals, worded from the figures the backend sends ---
  "quota.title.outOfMinutes": "Out of minutes",
  "quota.title.itemTooLong": "Too long for one import",
  "quota.refusal.noPlan":
    "Your plan has ended. Subscribe to keep saving to your library.",
  "quota.refusal.outOfMinutes":
    "You're out of minutes for this period. Upgrade to process this now.",
  "quota.refusal.outOfMinutesUntil":
    "You're out of minutes until {date}. Upgrade to process this now.",
  "quota.refusal.needsMore":
    "This import needs {needed} and you have {remaining} left until {date}. Upgrade to process it now.",
  "quota.refusal.needsMoreNoDate":
    "This import needs {needed} and you have {remaining} left. Upgrade to process it now.",
  "quota.refusal.betaOutOfMinutes":
    "You're out of minutes for this period.",
  "quota.refusal.betaOutOfMinutesUntil":
    "You're out of minutes until {date}.",
  "quota.refusal.betaNeedsMore":
    "This import needs {needed} and you have {remaining} left until {date}.",
  "quota.refusal.betaNeedsMoreNoDate":
    "This import needs {needed} and you have {remaining} left.",
  "quota.refusal.itemTooLong":
    "This is {duration} long, over the {max} a single import can use on your plan. Split it into shorter parts.",
  "quota.refusal.itemTooLongGeneric":
    "This is too long for a single import on your plan. Split it into shorter parts.",

  // --- Artifact refusals ---
  "artifacts.refusal.folderEmpty":
    "This folder has no source with a transcript yet. Add media, or wait for the ones you saved to finish processing.",
  "artifacts.refusal.mediaEmpty":
    "This item has no transcript yet, so there is nothing to generate from.",
  "artifacts.refusal.tooManySources":
    "This folder has {count} sources, over the {max} a single generation can read. Generate on a smaller subfolder instead.",
  "artifacts.refusal.tooMuchText":
    "There is too much text here for one generation. Generate on a smaller subfolder instead.",
  "artifacts.refusal.generic": "Unable to start this generation. Please try again.",

  // --- Plans and paywall copy ---
  "plan.hourlyRate": "≈ {price} an hour",
  "plan.card.allowance": "{duration} per month",
  "plan.card.perImport": "up to {duration} at a time",
  "plan.rec.cappedLargest":
    "You used up all {duration} this period. {plan} is the largest plan we offer.",
  "plan.rec.cappedNextUp":
    "You used up all {duration} this period. {plan} is the next size up.",
  "plan.rec.overLargest":
    "You've used {duration} this period — more than any plan includes. {plan} is the largest we offer.",
  "plan.rec.trialFloor":
    "You've used {duration} of your trial so far. {plan} keeps you on the plan you're already using.",
  "plan.rec.covering":
    "You've used {duration} this period. {plan} is the smallest plan that covers that.",
  "plan.badge.recommended": "RECOMMENDED FOR YOU",
  "plan.badge.yourTrial": "YOUR TRIAL PLAN",
  "plan.badge.bestValue": "BEST VALUE",
  "paywall.reason.trialOut":
    "Your trial minutes are spent, and they do not refill. Pick a plan to keep importing audio and video.",
  "paywall.reason.outNoDate":
    "You're out of minutes for this period. A larger plan gives you more now.",
  "paywall.reason.outWithDate":
    "You're out of minutes until {date}. A larger plan gives you more now.",
  "paywall.reason.trialLow":
    "{left} left in your trial, and trial minutes do not refill.",
  "paywall.reason.lowNoDate": "{left} left this period.",
  "paywall.reason.lowWithDate": "{left} left until {date}.",
  "plan.minutesRule":
    "Minutes cover the audio and video you send. Articles and web pages cost none, and reading your library is unlimited.",
  "plan.list.separator": ", ",
  "plan.list.lastConjunction": "{list} and {last}",
  "plan.source.web": "Articles & web pages",
  "plan.source.audioUrl": "Any audio link",
  "plan.source.notes": "Notes",
  "plan.cost.free.label": "Articles, web pages, X posts",
  "plan.cost.captions.label": "A YouTube video, whatever its length",
  "plan.cost.transcript.label": "A podcast that publishes its own text",
  "plan.cost.duration.label": "Audio, video, reels, voice notes",
  "plan.cost.document.label": "A document or a photo of a page",
  "plan.cost.textFile.label": "A note or a text file",
  "plan.cost.folder.label": "Generating across a whole folder",
  "plan.cost.value.free": "Free",
  "plan.cost.value.realLength": "Its real length",
  "plan.cost.value.perPages": "one minute per {pages} pages",
  "plan.cost.value.perSources": "one minute per {sources} items",
  "plan.trial.accessFull": "full access",
  "plan.trial.accessTier": "{tier} access",
  "plan.trial.generic":
    "Your free trial is running: {access}, at no charge and nothing to cancel.",
  "plan.trial.genericWithDate":
    "Your free trial is running: {access} until {date}, at no charge and nothing to cancel.",
  "plan.trial.days":
    "Your {days}-day free trial is running: {access}, at no charge and nothing to cancel.",
  "plan.trial.daysWithDate":
    "Your {days}-day free trial is running: {access} until {date}, at no charge and nothing to cancel.",
  // --- Account: plan card ---
  "account.plan.heading": "YOUR PLAN",
  "account.plan.checking": "Checking your plan...",
  "account.plan.unavailable": "Plan status unavailable",
  "account.plan.unavailableHint":
    "We could not load your subscription details. Your plan itself is unaffected.",
  "account.plan.retryA11y": "Retry loading plan details",
  "account.plan.none": "No active plan",
  "account.plan.noneHint":
    "Your minutes and reset date appear here once a subscription is active.",
  "account.plan.freeTrial": "Free trial",
  "account.plan.active": "Active plan",
  "account.plan.betaAccess": "Beta access",
  "account.plan.minutesLeft": "MINUTES LEFT",
  "account.plan.minutesLeftA11y":
    "{remaining} of {included} minutes left this period",
  "account.plan.unknownDate": "Unknown",
  "account.plan.resetDateA11y": "{label} {date}",
  "account.plan.resetDateUnknownA11y": "Reset date unknown",
  "account.plan.minutesRuleTrial": "{rule} Trial minutes do not refill.",
  "account.plan.minutesRuleBeta":
    "{rule} While the app is in beta, every account gets the largest plan's allowance.",
  // --- Reader tab: the preview, then the source text ---
  // "Transcript" is gone from every line below on purpose (task-363): the reader
  // is looking at the text of a source, and whether it was typed or spoken is a
  // pipeline detail. The `transcript.` key prefix stays — only the copy moved.
  "preview.essentials": "Key points",
  "preview.pending": "The preview is being written…",
  "preview.unavailable": "No preview for this source.",
  "transcript.heading": "Full text",
  "transcript.section.page": "Page text",
  "transcript.section.pageChip": "Page",
  "transcript.section.video": "Video {index} of {count}",
  "transcript.section.videoChip": "Video {index}",
  "transcript.section.jumpA11y": "Go to {label}",
  "transcript.empty": "No text available yet.",
  "transcript.emptyHint": "The text will appear once processing completes.",
  "transcript.loading": "Loading the text…",
  "transcript.incomplete.title": "Incomplete text",
  "transcript.incomplete.body":
    "The site reserves the rest of this article for its subscribers. Deepn could only read this beginning; the summary and the chat cover this part.",
  "transcript.incomplete.open": "Read the rest on the site",
  "transcript.notAvailable": "The full text is not available for this item.",
  "transcript.retryA11y": "Retry loading the text",
  // --- Sign in / sign up ---
  "auth.email": "Email",
  "auth.password": "Password",
  "auth.emailPlaceholder": "you@example.com",
  "login.title": "Sign in",
  "login.subtitle": "Get back to your library.",
  "login.welcome": "Welcome to {brand}",
  "login.passwordPlaceholder": "Your password",
  "login.submit": "Sign In",
  "login.submitA11y": "Sign in with email",
  "login.noAccount": "Don't have an account?",
  "login.signUpLink": "Create an account",
  "login.failed": "We could not sign you in. Check your connection and try again.",
  "register.title": "Create your account",
  "register.subtitle": "To find your library everywhere.",
  "register.passwordPlaceholder": "At least 12 characters",
  "register.submit": "Create my account",
  "register.submitA11y": "Create account with email",
  "register.hasAccount": "Already have an account?",
  "register.signInLink": "Sign In",
  "register.failed":
    "Your account could not be created. Check your connection and try again.",
  // --- Reading language setting ---
  "common.goBack": "Go back",
  "readingLanguage.title": "Reading Language",
  "readingLanguage.selectA11y": "Select {language} as reading language",
  "readingLanguage.disclaimer":
    "Changing this setting affects future content only. Existing summaries and translations will not be re-processed.",
  "readingLanguage.saved": "Language updated successfully",
  "readingLanguage.saveA11y": "Save reading language",
  // Once-a-month reading-language guard-rail (task-396). Changing the language
  // re-translates every media opened afterwards, so the backend allows one change
  // per month and answers `reading_language_change_too_soon` past that. One
  // sentence serves both sides of it — the notice the screen shows while it holds
  // and the refusal a save gets anyway — and the dateless form is the fallback for
  // a refusal that reached the app without its date.
  "readingLanguage.changeLimit":
    "You can change your reading language once a month. The next change will be possible on {date}.",
  "readingLanguage.changeLimitNoDate":
    "You can change your reading language once a month, and this month's change has already been used.",
  // Shared with the onboarding step, which saves the same setting.
  "readingLanguage.saveFailed":
    "Your reading language could not be saved. Please try again.",

  // --- Delete account ---
  "deleteAccount.title": "Delete Account",
  "deleteAccount.warningTitle": "This cannot be undone",
  "deleteAccount.warningBody":
    "Deleting your account erases it permanently, along with everything you saved. We cannot restore it afterwards, not even on request.",
  "deleteAccount.erasedHeading": "What gets erased",
  "deleteAccount.erased.library": "Your library and folders",
  "deleteAccount.erased.artifacts":
    "Every transcript, summary, note, flashcard and quiz",
  "deleteAccount.erased.digests": "Your daily and weekly digests",
  "deleteAccount.erased.search": "Your library's search index",
  "deleteAccount.erased.identity": "Your email address and sign-in details",
  "deleteAccount.subscriptionHeading": "Your subscription",
  "deleteAccount.subscriptionBodyApple":
    "Deleting your account does not cancel your subscription. Apple keeps billing you until you cancel it in your store settings, so cancel there first.",
  "deleteAccount.subscriptionBodyGoogle":
    "Deleting your account does not cancel your subscription. Google keeps billing you until you cancel it in your store settings, so cancel there first.",
  "deleteAccount.manageApple": "Manage subscription in the App Store",
  "deleteAccount.manageGoogle": "Manage subscription in the Play Store",
  "deleteAccount.copyHeading": "Want a copy first?",
  "deleteAccount.copyBody":
    "Email us before you delete and we will send you a copy of your data within one month.",
  "deleteAccount.emailA11y": "Email {address}",
  "deleteAccount.acknowledge":
    "I understand my account and all my data will be erased permanently.",
  "deleteAccount.acknowledgeA11y": "I understand this cannot be undone",
  "deleteAccount.submit": "Delete My Account",
  "deleteAccount.submitA11y": "Delete my account",
  "deleteAccount.confirmTitle": "Delete account?",
  "deleteAccount.confirmBody":
    "This permanently erases your account and everything in it. This cannot be undone.",
  "deleteAccount.confirmAction": "Delete forever",
  // The purge is idempotent and leaves the account usable when it fails, so
  // trying again is genuinely the way out of this one.
  "deleteAccount.failed":
    "Your account could not be deleted. Please try again.",
  // --- Account tab ---
  "account.notSet": "Not set",
  "account.subscription.manage": "Change plan",
  "account.subscription.manageHint": "Compare the plans and switch",
  "account.subscription.viewPlans": "View plans",
  "account.subscription.viewPlansHint": "See what each subscription includes",
  "account.subscription.upgrade": "Upgrade",
  "account.subscription.upgradeHint": "Unlock more minutes of audio and video",
  "account.featureRequests": "Feature Requests",
  "account.reportBug": "Report a Bug",
  "account.signOut": "Sign Out",
  "account.signOutConfirm": "Are you sure you want to sign out?",
  "account.signOutAction": "Yes, sign out",
  "account.feedbackUnavailable": "Feedback unavailable",
  "account.feedbackUnavailableBody":
    "The feedback board is not configured yet. Please try again later.",

  // --- Interface language setting ---
  "uiLanguage.title": "App Language",
  "uiLanguage.disclaimer":
    "This is the language of the app itself. What your summaries and transcripts are written in is the reading language, set separately.",
  "uiLanguage.followDevice": "Match my device",
  "uiLanguage.selectA11y": "Use {language} for the app",
  "settings.uiLanguage.restartTitle": "Restart to finish switching",
  "settings.uiLanguage.restartBody":
    "This language is read right to left, so the app has to restart before the layout follows. Close it and open it again.",
  // --- Settings: theme ---
  "theme.title": "Theme",
  "theme.disclaimer":
    "This is how the app looks. The choice stays on this device.",
  "theme.followDevice": "Match my device",
  "theme.light": "Light",
  "theme.dark": "Dark",
  "theme.selectA11y": "Select {theme}",
  // --- Onboarding: reading language ---
  "onboarding.language.title": "Choose your reading language",
  "onboarding.language.subtitle":
    "Content will be translated to this language when needed.",
  "onboarding.language.continueA11y": "Continue with selected language",
  // --- Library / search tab ---
  "search.backToTop": "Back to top",
  "search.placeholder": "Search your library...",
  "search.clearA11y": "Clear search query",
  "search.folders": "Folders",
  "search.foldersToggleHint": "Shows or hides your folders",
  "search.newFolder.a11y": "Create a folder",
  "search.newFolder.title": "New folder",
  "search.newFolder.create": "Create",
  "search.allMedia": "All media",
  "search.noFolders":
    "No folders yet. Organize media into folders when you save them.",
  "search.openFolderA11y": "Open folder {name}",
  "search.resultCount.one": "{count} result",
  "search.resultCount.other": "{count} results",
  "search.endOfResults": "End of results",
  "search.noResultsTitle": "No results found",
  "search.noMatches": "No matches for \"{query}\". Try different keywords.",
  "search.emptyLibrary": "Your library is empty",
  "search.emptyLibraryHint":
    "Share a link from any app, or import a file from the Inbox, and it shows up here.",
  "search.failed":
    "Your search could not be completed. Check your connection and try again.",
  "search.foldersLoadFailed": "Unable to load your folders.",
  "search.libraryLoadFailed": "Unable to load your library.",
  "search.retryLibraryA11y": "Retry loading your library",
  "search.retryFoldersA11y": "Retry loading folders",
  "search.retrySearchA11y": "Retry the search",
  // --- Bottom tab bar ---
  "tabs.home": "Home",
  "tabs.search": "Search",
  // The name of the feature, kept as such by every locale: translated by the
  // language's word for "summary" it collides with `artifacts.type.summaryShort`,
  // and two different things in the app end up carrying one name.
  "tabs.digest": "Digest",
  "tabs.account": "Account",
  // --- Home tab ---
  "home.loading": "Loading your inbox...",
  "home.retryA11y": "Retry loading inbox",
  "home.discussion": "Discussion",
  "home.learningPending": "In preparation",
  "home.continueLearning": "Continue learning",
  "home.recentlyAdded": "Recently added",
  "home.takePhotoA11y": "Take a photo",
  "home.unsortedReview": "Unsorted review",
  "home.unsortedReviewA11y": "Review your unsorted media, {count}",
  "home.empty": "Your shared media will appear here.",
  "home.emptyHint":
    "Share a link from any app, or tap + to import a file or take a photo.",
  "home.untitledFolder": "Folder",
  // --- Unsorted review (triage of the default folder) ---
  "unsortedReview.title": "Unsorted review",
  "unsortedReview.position": "{current} / {total}",
  "unsortedReview.positionA11y": "Source {current} of {total}",
  "unsortedReview.closeA11y": "Close unsorted review",
  "unsortedReview.loadFailed":
    "Unable to load your unsorted media. Please try again.",
  "unsortedReview.noBlurb": "No short summary for this one yet.",
  "unsortedReview.discard": "Discard",
  "unsortedReview.discardA11y": "Discard {title}",
  "unsortedReview.discardFailed":
    "This source could not be discarded. Please try again.",
  "unsortedReview.deepen": "Deepen",
  "unsortedReview.deepenA11y": "Open {title}",
  "unsortedReview.save": "Save",
  "unsortedReview.saveA11y": "Save {title} to a folder",
  "unsortedReview.doneTitle": "Nothing left to sort",
  "unsortedReview.doneBody": "Everything that was waiting has been dealt with.",
  // --- Digest tab ---
  "digest.daily": "Daily",
  "digest.weekly": "Weekly",
  "digest.mediaCount.one": "{count} media item",
  "digest.mediaCount.other": "{count} media",
  "digest.position": "{current} / {total}",
  "digest.positionA11y": "Media {current} of {total}",
  "digest.loadFailed": "Failed to load digest",
  "digest.tryAgain": "Try Again",
  "digest.emptyDaily": "Nothing to review from the last 24 hours",
  "digest.emptyWeekly": "Nothing to review from the last 7 days",
  "digest.emptyDailyHint": "What you save appears here for 24 hours, refreshed within five minutes.",
  "digest.emptyWeeklyHint": "What you save appears here for 7 days, refreshed within five minutes.",
  // --- Folder picker (modal) ---
  "folderPicker.title": "Folder",
  "folderPicker.saveA11y": "Save selection",
  "folderPicker.searchPlaceholder": "Search",
  "folderPicker.unsorted": "Unsorted",
  "folderPicker.myFolders": "My folders",
  "folderPicker.createA11y": "Create new folder",
  "folderPicker.namePlaceholder": "Folder name",
  "folderPicker.confirm": "Confirm",
  "folderPicker.collapse": "Collapse",
  "folderPicker.expand": "Expand",
  "folderPicker.noMatches": "No folders match your search",
  "folderPicker.loadFailed": "Failed to load folders",
  "folderPicker.saveFailed": "Failed to save folder",
  "folderPicker.createFailed": "Failed to create folder",

  // --- Folders explorer ---
  "folders.loading": "Loading folders...",
  "folders.loadFailed": "Unable to load your folders. Please try again.",
  "folders.empty": "No folders yet",
  "folders.emptyHint":
    "Organize media into folders when you save them to find them here.",
  "folders.emptySubtitle": "Empty",
  "folders.childCount.one": "{count} folder",
  "folders.childCount.other": "{count} folders",
  // --- Media detail ---
  "media.tab.reader": "Reader",
  "media.tab.ai": "Notebook",
  "media.sectionsA11y": "Media sections",
  "media.loadFailed": "Unable to load media details.",
  "media.retryA11y": "Retry loading media details",
  "media.timeoutTitle": "This is taking longer than usual.",
  "media.sending.file": "Uploading your file…",
  "media.sending.other": "Sending to your library…",
  "media.sending.hint": "This page will show your content as soon as it arrives.",
  "media.sending.lost": "This import is no longer in progress. You will find it in your library.",
  "media.refresh": "Refresh",
  "media.refreshA11y": "Refresh media status",
  "media.failedTitle": "Processing failed",
  "media.failedFallback": "An unexpected error occurred.",
  "media.processing.audio": "Transcribing audio...",
  "media.processing.video": "Transcribing video...",
  "media.processing.extracting": "Extracting content...",
  "media.transcriptLoadFailed": "Unable to load the text right now.",
  "media.movedToNamed": "Moved to \"{name}\"",
  "media.movedToFolder": "Moved to folder",
  "media.removedFromFolder": "Removed from folder",
  "media.openFailed": "Couldn't open {host}",
  "media.openFileA11y": "Open the file",
  "media.fileOpening": "Opening the file…",
  "media.fileUnavailable": "This file can't be opened right now.",
  "media.fileNoApp": "No app on this phone can open this file.",
  "media.audio.play": "Play",
  "media.audio.pause": "Pause",
  "media.audio.position": "Playback position",
  "media.audio.voiceMessage": "Voice message {index}",
  "media.openSourceA11y": "Open on {host}",
  "media.readingProgressA11y": "Reading progress",

  // --- Folder detail ---
  "folder.tab.sources": "Sources",
  "folder.tab.ai": "Notebook",
  "folder.sectionsA11y": "Folder sections",
  "folder.loadFailed": "Unable to load this folder. Please try again.",
  "folder.retryA11y": "Retry loading folder",
  "folder.artifactsLoadFailed":
    "Unable to load generated content. Please try again.",
  "folder.empty": "This folder is empty",
  "folder.emptyHint":
    "Media you save into this folder will show up here.",
  // --- Bug report ---
  "bugReport.subject": "Subject",
  "bugReport.subjectPlaceholder": "Brief summary of the issue",
  "bugReport.subjectA11y": "Bug report subject",
  "bugReport.description": "Description",
  "bugReport.descriptionPlaceholder":
    "Steps to reproduce, what you expected, what happened instead...",
  "bugReport.descriptionA11y": "Bug report description",
  "bugReport.attachment": "Attachment (optional)",
  "bugReport.attachmentHint": "Image, video, PDF, or ZIP — up to {max}",
  "bugReport.attach": "Attach File",
  "bugReport.attachA11y": "Attach a file to the bug report",
  "bugReport.attachChoose": "Choose a source",
  "bugReport.photoLibrary": "Photo Library",
  "bugReport.files": "Files",
  "bugReport.removeFileA11y": "Remove attached file",
  "bugReport.submit": "Submit",
  "bugReport.submitA11y": "Submit bug report",
  "bugReport.submitting": "Submitting report...",
  "bugReport.uploading": "Uploading attachment...",
  "bugReport.submitted": "Report Submitted",
  "bugReport.submittedBody":
    "Thanks for telling us. We read every report and will look into this one.",
  "bugReport.doneA11y": "Done, return to account",
  "bugReport.closeA11y": "Close bug report form",
  "bugReport.submitFailed": "Failed to submit bug report. Please try again.",
  // The report itself is fine; only its attachment did not go through. So this
  // names the way forward that does not need the attachment at all.
  "bugReport.attachmentFailed":
    "Your attachment could not be sent. Remove it and send the report on its own, or try again.",
  "bugReport.pickFileFailed": "Failed to select file. Please try again.",
  "bugReport.pickImageFailed": "Failed to select image. Please try again.",
  "bugReport.fileTypeTitle": "File type not allowed",
  "bugReport.fileTypeAccepted": "Accepted file types: {list}",
  "bugReport.fileTooLargeTitle": "File too large",
  "bugReport.fileTooLarge": "Maximum file size is {max}. Your file is {size}.",
  // --- Paywall screen ---
  "paywall.title": "Choose Your Plan",
  "paywall.plansLoadFailed":
    "We could not load the plans. Check your connection and try again.",
  "paywall.tryAgain": "Try again",
  "paywall.pricesUnavailable":
    "Prices are unavailable — the {store} is not offering these subscriptions right now.",
  "paywall.selectorLabel": "Choose how much you send each month",
  "paywall.selectorLabelReadOnly": "What each plan gives you",
  "paywall.priceUnavailableA11y": "price unavailable",
  "paywall.pricePerMonthA11y": "{price} per month",
  "paywall.promise":
    "Everything you send comes back as text you can read, search and keep.",
  "paywall.pricePeriod": "/mo",
  "paywall.sourcesHeading": "What you can send",
  "paywall.filesHeading": "Files from your phone",
  "paywall.costHeading": "What it costs in minutes",
  "paywall.ctaChoose": "Choose a plan",
  "paywall.ctaStart": "Start with {plan} — {price}/mo",
  "paywall.purchaseSuccess": "Purchase Successful",
  "paywall.purchaseSuccessBody": "Your subscription is now active. Enjoy!",
  "paywall.purchasePending": "Purchase Pending",
  "paywall.purchasePendingBody":
    "Your purchase is awaiting approval. You will be notified when it is complete.",
  "paywall.purchaseFailed": "Purchase Failed",
  "paywall.unexpectedError": "An unexpected error occurred. Please try again.",
  // --- Why a purchase did not go through, worded from the store's code ---
  // `purchaseService` returns a stable code, never the SDK's own sentence, which
  // is written for a developer and in one language. Only the two the reader can
  // act on say what to do; the rest say it is not on them.
  "purchaseError.storeProblem":
    "The store could not complete the purchase. Please try again in a moment.",
  "purchaseError.notAllowed":
    "Purchases are turned off on this device. Check your device restrictions, then try again.",
  "purchaseError.paymentInvalid":
    "Your payment could not be taken. Check the payment method in your store account, then try again.",
  "purchaseError.alreadyOwned":
    "You already have this subscription. It is active on the store account that bought it.",
  "purchaseError.failed":
    "The purchase could not be completed. Nothing was charged. Please try again.",
  "paywall.renewalTerms":
    "Payment is charged to your {store} account at confirmation of purchase. The subscription renews monthly unless it is cancelled at least 24 hours before the end of the current period, and your account is charged for the renewal within the 24 hours before it.",
  "paywall.terms": "Terms of Use",
  "paywall.privacy": "Privacy Policy",
  "paywall.cancelAnytime": "Cancel anytime in your {store} account.",
  // --- Artifact detail ---
  "artifact.loadFailed": "Unable to load this artifact.",
  "artifact.failedTitle": "Unable to load",
  "artifact.retryA11y": "Retry loading artifact",
  "artifact.notReady": "Not ready yet",
  "artifact.pendingBody":
    "This artifact is still being generated. Come back in a moment.",
  "artifact.refreshA11y": "Refresh artifact",
  "artifact.generationFailedTitle": "Generation failed",
  "artifact.generationFailedBody":
    "This artifact could not be generated, and nothing is running any more. Generate it again to try.",
  "artifact.regenerate": "Generate again",
  "artifact.regenerateA11y": "Generate this artifact again",
  "artifact.regenerating": "Starting...",
  "artifact.regenerationQueued":
    "Generation restarted. Come back in a moment.",
  "artifact.importance.core": "Core",
  "artifact.importance.supporting": "Supporting",
  "artifact.section.keyPoints": "Key points",
  "artifact.section.takeaway": "Takeaway",
  "artifact.section.quotes": "Notable quotes",
  "artifact.section.objectives": "Objectives",
  "artifact.section.concepts": "Concepts",
  "artifact.section.actionItems": "Action items",
  "artifact.section.glossary": "Glossary",
  "artifact.noFlashcards": "No flashcards in this artifact.",
  "artifact.question": "QUESTION",
  "artifact.answer": "ANSWER",
  "artifact.noQuestions": "No questions in this artifact.",
  "artifact.quizProgress": "Quiz progress",
  "artifact.questionPosition": "Question {index} of {total}",
  "artifact.cardPosition": "Card {index} of {total}",
  "artifact.flashcards.progress": "Flashcard progress",
  "artifact.flashcards.reveal": "Show the answer",
  "artifact.flashcards.again": "Review again",
  "artifact.flashcards.known": "I knew it",
  "artifact.flashcards.tallyA11y": "{known} known, {again} to review",
  "artifact.flashcards.doneTitle": "Session complete",
  "artifact.flashcards.scoreTotal": "of {total}",
  "artifact.flashcards.scoreA11y": "{known} of {total} known",
  "artifact.flashcards.doneAll": "You knew every card.",
  "artifact.flashcards.doneSome": "Go over the ones you missed now, while it’s fresh.",
  "artifact.flashcards.reviewMissed": "Review the missed cards",
  "artifact.flashcards.restart": "Start over",
  "artifact.explanation": "EXPLANATION",
  "artifact.optionA11y": "Option {label}: {text}{state}",
  // --- Share confirmation ---
  // The whole modal, in the nominal case: the save is already under way, so the
  // only thing left to ask is where it should live (task-389).
  "share.inProgress.body": "Your media is being saved to your second brain.",
  "share.inProgress.duplicate": "This media is already in your second brain.",
  "share.inProgress.question": "Would you also like to file it in a folder?",
  "share.processing": "Processing shared content...",
  "share.invalid": "Cannot save this content",
  "share.saveFailed": "Save failed",
  "share.reject.noText":
    "This note has no text to save. If it is locked, unlock it and share it again.",
  "share.reject.tooLong":
    "This note is too long to save: {count} characters, and {max} is the maximum.",
  "share.reject.nothingToSave":
    "There is nothing here we can save yet. Try sharing the text of the note.",
  // The formats are named rather than the MIME type that was refused: one is
  // something to act on, the other is a string out of a header.
  "share.reject.audioFormat":
    "This audio format cannot be imported. Supported formats: {formats}.",
  // The three submissions, when they fail for a reason nothing else identified.
  "share.saveLinkFailed": "This link could not be saved. Please try again.",
  "share.saveContentFailed":
    "This content could not be saved. Please try again.",
  "share.importFileFailed":
    "This file could not be imported. Please try again.",
  // Only the filing failed, never the save — so this says where the media is
  // rather than offering a retry the modal no longer has room for.
  "share.folderFailed":
    "The folder could not be applied. Your media is saved, and you can file it from your library.",
  // --- Local import (file picker, camera, gallery) ---
  "import.filesUnavailable": "Could not open your files",
  "import.filesUnavailableBody":
    "The file browser could not be opened. Please try again.",
  "import.formatNotSupported": "Format not supported",
  "import.cameraUnavailable": "Camera unavailable",
  "import.cameraUnavailableBody":
    "The camera could not be started on this device.",
  "import.cameraPermission": "Camera access needed",
  "import.cameraPermissionAsk":
    "Allow camera access to capture a document or a page you want to import.",
  "import.cameraPermissionSettings":
    "Camera access is turned off. Enable it for this app in your device settings to capture a document.",
  "import.galleryUnavailable": "Gallery unavailable",
  "import.galleryUnavailableBody":
    "Your photo gallery could not be opened. Please try again.",
  "import.photoTooLarge": "Photo too large",
  "import.photoNotSupported": "Photo not supported",
  "upload.reject.extension":
    "Files with the .{extension} extension cannot be imported. Supported formats: {formats}.",
  "upload.reject.noExtension":
    "This file has no recognizable extension. Supported formats: {formats}.",
  "upload.reject.empty": "This file is empty, so there is nothing to import.",
  "upload.reject.tooLarge":
    "This file is {size}, over the {max} limit for a single import.",
  // One sentence per way a transfer can die, because the way out is a different
  // one each time. A single sentence used to cover all three and it blamed the
  // connection for a file that was never read — no network was involved.
  "upload.transferFailed.read":
    "This file could not be read from your phone. Open it in the app it came from, then share it again.",
  "upload.transferFailed.network":
    "This file could not be sent. Check your connection and try again.",
  "upload.transferFailed.rejected":
    "This file was not accepted. Please try importing it again.",
  "home.loadFailed": "Unable to load your inbox. Please try again.",
  "share.unsupportedFile": "This file type is not supported yet.",
  "share.signInLinks": "You must be signed in to save links.",
  "share.signInContent": "You must be signed in to save content.",
  "share.signInFiles": "You must be signed in to import files.",
  "transcript.translating": "Translating the text...",
  "transcript.translationFailed":
    "Translation failed. Showing the original text.",
  "transcript.translationStalled":
    "Still translating. It is taking longer than usual, so the original text is shown until the translation is ready.",
  "transcript.checkTranslation": "Check again",
  "transcript.checkTranslationA11y": "Check whether the translation is ready",
  // The switch on the "Full text" title row, on a media served translated
  // (task-419). `{language}` is the language the tap switches *to*: a short tag
  // on the pill, where the row has a title to share, and the language's own name
  // in the label a screen reader reads out.
  "transcript.viewOriginal": "View the original ({language})",
  "transcript.viewOriginalA11y": "Show the original text ({language})",
  "transcript.viewTranslation": "View the translation ({language})",
  "transcript.viewTranslationA11y": "Show the translated text ({language})",
  "transcript.originalLoadFailed": "The original text could not be loaded.",
  "paywall.subtitle":
    "Every plan does everything. They differ only in how much you send.",

  // --- The fallback the app shows instead of dying on a JavaScript error ---
  "startupError.title": "The app couldn't start",
  "startupError.body":
    "An unexpected error interrupted the app while it was starting. Trying again usually gets you back in.",
  "startupError.retryA11y": "Try starting the app again",

  // --- The name of a media nothing named (task-400) ---
  // The backend stores a label *key* and the save date, never a sentence: this
  // is where the two become one, in the reader's language and with the date
  // written the way their locale writes it. A catalogue is free to reorder the
  // two halves or to change the separator — `ja` and `zh` parenthesise the date
  // rather than dashing it.
  "mediaTitle.generic": "{label} — {date}",
  "mediaTitle.label.youtubeVideo": "YouTube video",
  "mediaTitle.label.podcastEpisode": "Podcast episode",
  "mediaTitle.label.article": "Article",
  "mediaTitle.label.video": "Video",
  "mediaTitle.label.imagePost": "Image post",
  "mediaTitle.label.instagramVideo": "Instagram video",
  "mediaTitle.label.tiktokVideo": "TikTok video",
  "mediaTitle.label.instagramPost": "Instagram post",
  "mediaTitle.label.facebookVideo": "Facebook video",
  "mediaTitle.label.facebookPost": "Facebook post",
  "mediaTitle.label.xPost": "X post",
  "mediaTitle.label.audioNote": "Audio note",
  "mediaTitle.label.voiceNote": "Voice note",
  "mediaTitle.label.sharedNote": "Shared note",
  "mediaTitle.label.document": "Document",
  "mediaTitle.label.photo": "Photo",
  // Reached by a source the pipeline could not place, and by a label key a
  // newer backend sends that this build does not know.
  "mediaTitle.label.savedItem": "Saved item",

  // --- The Sources tab of a folder: group captions and subfolder cards ---
  // The captions only show when the folder has subfolders; `{count}` is the
  // number of sources stored directly in the folder.
  "folder.section.folders": "Folders",
  "folder.section.sources": "Sources · {count}",
  // `{items}` and `{folders}` are the already-pluralised `common.itemCount` and
  // `folders.childCount` the card shows under the name.
  "folder.subfolderA11y": "Open folder {name}, {items}",
  "folder.subfolderWithChildrenA11y": "Open folder {name}, {items}, {folders}",

  // --- The chat composer and its conversation modal (task-502) ---
  // The chat field's invitation, the same words in the resting dock and in the
  // open composer, where it shares one line with the web search globe and the
  // send button. It must fit that line at the default text size: about 184 wide
  // on a 360 dp Android phone and 238 pt on a 414 pt iPhone (measured: the
  // longest English one is 165). Past that, the composer ellipsizes it; it
  // never wraps.
  "chat.dock.askMedia": "Ask about this source…",
  "chat.dock.askFolder": "Ask about this folder…",
  "chat.dock.openA11y": "Opens the conversation",
  "chat.conversation.jumpToBottom": "Jump to the latest message",
  "chat.conversation.closeA11y": "Close the conversation",
  "chat.conversation.newConversation": "New conversation",
  "chat.conversation.discardTitle": "Discard your draft?",
  "chat.conversation.discardBody": "Starting a new conversation will discard the question you have not sent.",
  "chat.conversation.discardAction": "Discard and start",
  "chat.drift.added.one": "This conversation doesn’t read the source added to the folder since it started.",
  "chat.drift.added.other": "This conversation doesn’t read the {count} sources added to the folder since it started.",
  "chat.drift.removed.one": "This conversation still reads the source removed from the folder since it started.",
  "chat.drift.removed.other": "This conversation still reads the {count} sources removed from the folder since it started.",
  "chat.drift.both": "The folder has changed since this conversation started: {added}, {removed}. It still reads the earlier selection.",
  "chat.drift.addedCount.one": "{count} source added",
  "chat.drift.addedCount.other": "{count} sources added",
  "chat.drift.removedCount.one": "{count} removed",
  "chat.drift.removedCount.other": "{count} removed",
  "chat.a11y.answerInterrupted": "The answer was interrupted.",
  "chat.composer.hint": "Return adds a new line; the send button sends.",
  "chat.composer.sendA11y": "Send the question",
  "chat.composer.stopA11y": "Stop the answer",
  "chat.composer.webSearchA11y": "Search the web",
  "chat.composer.webSearchHint": "When on, the next answer draws on a web search.",
  "chat.thread.copy": "Copy answer",
  "chat.thread.copied": "Copied",
  "chat.thread.copyFailed": "Could not copy. Try again.",
  "chat.thread.questionA11y": "Your question: {text}",
  "chat.thread.sourceA11y": "source: {title}",
  "chat.thread.openSourceA11y": "Open the source {title}",
  "chat.thread.webSourceA11y": "web page: {title}",
  "chat.thread.openWebSourceA11y": "Open the web page {title}",
  "chat.thread.webSourcesTitle": "Web pages consulted",
  "chat.thread.searchingWeb": "Searching the web…",
  "chat.thread.waitingForSource": "Waiting for extraction — question kept in this session.",
  "chat.thread.sending": "Sending your question…",
  "chat.thread.retrySend": "Retry sending",
  "chat.thread.interruptedCancelled": "Stopped. The answer above is incomplete.",
  "chat.thread.interruptedOutputLimit": "The answer reached its maximum length and stops here.",
  "chat.thread.interruptedError": "An error interrupted the answer. What arrived is kept.",
  "chat.thread.failed": "No answer could be produced.",
  "chat.thread.retry": "Ask again",
  "chat.a11y.answerStarted": "The answer is being written.",
  "chat.a11y.answerReady": "The answer is ready.",
  "chat.refusal.scopePreparing": "{count} sources are still being prepared. Try again in a moment.",
  "chat.refusal.questionTooLong": "This question is {length} characters long; the limit is {max}. Shorten it and try again. Your draft is preserved.",
  "chat.refusal.conversationFull": "This conversation has reached {max} questions. Start a new one to keep going.",
  "chat.refusal.contextBudget": "The question and conversation exceed the available context. Shorten your question or start a new conversation. Your draft is preserved.",
  "chat.refusal.turnInFlight": "An answer is still on its way. Wait for it before asking again.",
  "chat.refusal.turnCountChanged": "The conversation changed in the meantime. Try again.",
  "chat.refusal.stale": "This answer has already ended.",
  "chat.refusal.notFound": "This conversation no longer exists.",
  "chat.refusal.generic": "The question could not be sent. Try again.",

  "chat.history.open": "Past conversations",
  "chat.history.title": "Past conversations",
  "chat.history.back": "Back to the conversation",
  "chat.history.empty": "No past conversation yet.",
  "chat.history.untitled": "Conversation with no question yet",
  "chat.history.deleteA11y": "Delete the conversation {title}",
  "chat.history.confirmTitle": "Delete this conversation?",
  "chat.history.confirmBody": "“{title}” and all its answers will be deleted for good.",
  "chat.history.loadMore": "Show more",
  "chat.history.error": "The conversations could not be loaded.",
  "auth.forgotPassword": "Forgot password?",
  "auth.recoveryTitle": "Forgot password?",
  "auth.recoveryHint": "Enter your email address.",
  "auth.sendCode": "Send code",
  "auth.code": "Code",
  "auth.confirmCode": "Verify",
  "auth.newPassword": "New password",
  "auth.savePassword": "Save",
  "auth.resendCode": "Send another code",
  "auth.verified": "Email verified.",
  "auth.passwordChanged": "Password changed.",
  "auth.backToLogin": "Back to sign in",
  "auth.codeInvalid": "This code is invalid. Check it and try again.",
  "auth.codeExpired": "This code has expired. Request another one.",
  "auth.passwordPolicy": "12+ characters · uppercase · lowercase · number",
  "auth.rateLimited": "Too many requests or email limit reached. Try again later.",
  "auth.resetRequired": "Reset your password to sign in.",
  "auth.showPassword": "Show password",
  "auth.hidePassword": "Hide password",
  "auth.changeEmail": "Change",
  "auth.unavailable": "Sign-in is temporarily unavailable. Please try again.",
  "auth.appleFailed": "Apple sign-in failed. Please try again.",
  "auth.socialOnly": "This account has no password: sign in with Apple or Google.",
  "auth.linkRequired": "A Deepn account already uses this email. Sign in with {methods} to add {provider} to it.",
  "auth.linkExpired": "Adding this sign-in method took too long. Please start again.",
  "auth.providerInUse": "This Google or Apple account already belongs to another Deepn account.",
  "auth.method.password": "your password",
  "auth.method.apple": "Apple",
  "auth.method.google": "Google",
  "intro.share.title": "Save from any app",
  "intro.share.bodyIos": "In YouTube, Instagram, Facebook, LinkedIn, Spotify or Safari, tap {share} then {app}. The media lands in your library.",
  "intro.share.bodyAndroid": "In YouTube, Instagram, Facebook, LinkedIn, Spotify or Chrome, tap {share} Share, then {app}. The media lands in your library.",
  "intro.next": "Next",
  "intro.start": "Let’s go",
  "intro.worksWith": "Works with",
  "intro.everywhere.title": "On your phone and your computer",
  "intro.everywhere.body": "Your library follows you in the app and on the web.",
  "betaFeedback.intro": "During the beta, your feedback goes through TestFlight: it reaches us with the screenshot and your iPhone’s model.",
  "betaFeedback.step1": "Go to the screen where the problem is.",
  "betaFeedback.step2": "Take a screenshot: side button and volume up, at the same time.",
  "betaFeedback.step3": "Tap the thumbnail in the bottom-left corner, circle the problem if needed, then tap [Done].",
  "betaFeedback.step4": "Choose [Share Beta Feedback].",
  "betaFeedback.step5": "Describe what’s wrong, then tap [Submit].",
  "betaFeedback.alt": "Another way: open the TestFlight app, choose Deepn, then [Send Beta Feedback].",
  "betaFeedback.volumeUp": "Volume +",
  "betaFeedback.sideButton": "Side button",
  "betaFeedback.done": "Got it",
  "welcome.carouselA11y": "What Deepn does",
  "welcome.previous": "Previous page",
  "welcome.next": "Next page",
  "welcome.deep.title": "Keep what matters.\nGo deeper.\nLearn.",
  "welcome.deep.save": "Save podcasts, videos, reels, web articles, PDFs and much more.",
  "welcome.deep.chat": "Talk about your content with AI.",
  "welcome.deep.review": "Create quizzes, flashcards and summaries to review.",
  "welcome.art.video": "Video",
  "welcome.art.podcast": "Podcast",
  "welcome.art.article": "Article",
  "welcome.art.videoTitle": "The brain at night",
  "welcome.art.podcastTitle": "Sleep and memory",
  "welcome.art.articleTitle": "Sleeping to learn",
  "welcome.art.sources": "Sources",
  "welcome.art.chat": "AI chat",
  "welcome.art.chatQuestion": "Does sleep help memory?",
  "welcome.art.chatThinking": "Reading your sources",
  "welcome.art.quiz": "Quiz",
  "welcome.art.quizQuestion": "Which sleep fixes memory?",
  "welcome.art.quizWrong": "Light",
  "welcome.art.quizRight": "Deep",
  "welcome.art.linkKinds": "An article, a video or a podcast episode",
  "welcome.browser.title": "Save from your browser",
  "welcome.browser.body": "The Chrome and Edge extension keeps the page you are reading in one click. You can also paste a link or drop a file.",
  "welcome.phone.title": "And from your phone",
  "welcome.phone.body": "With the Deepn app for iPhone and Android, share a video, a podcast or an article from any app.",
  "welcome.art.saved": "Saved to Deepn",
  "welcome.art.pasteLink": "Paste a link",
  "welcome.art.dropFile": "Drop a file",
  "welcome.art.dropFileDetail": "PDF, DOCX, MP3, M4A… dropped on the page",
  "auth.continueWithApple": "Continue with Apple",
  "auth.rulesA11y": "Password requirements",
  "auth.rule.length": "12 characters",
  "auth.rule.upper": "An uppercase letter",
  "auth.rule.lower": "A lowercase letter",
  "auth.rule.digit": "A number",
  "auth.confirmPassword": "Confirm password",
  "auth.passwordsMatch": "The passwords match.",
  "auth.passwordsMismatch": "The two passwords don’t match.",
  "register.legal": "Our {privacy} explains how Deepn handles your data.",
  "register.existsTitle": "You already have an account",
  "register.existsBody": "This address is already registered on Deepn.",
  "auth.forgotPasswordAction": "Forgot password",
  "login.wrongPassword": "Incorrect password. Try again, or {reset}.",
  "login.resetLink": "reset it",
  "auth.codeTitle": "A code is waiting for you",
  "auth.codeSentTo": "6-digit code sent to",
  "auth.codeHelp": "Not received? Check your spam folder, or {resend}.",
  "auth.resendLink": "resend the code",
  "auth.resendIn": "resend the code in {time}",
  "auth.openMail": "Open {provider}",
  "auth.back": "Back",
} as const;
