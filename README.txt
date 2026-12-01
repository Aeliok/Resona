RESONA 0.8.36R
Download music from YouTube and SoundCloud links (with embedded cover art) and play it in a pure-black player.
Made by aeliok · © aeliok, all rights reserved.

INSTALL
  1. Run Resona-Setup.exe  ->  Install.
     It installs per user (no administrator rights) to %LOCALAPPDATA%\Programs\Resona, adds a Start menu entry
     (and an optional desktop shortcut) and an entry in Settings > Apps for uninstalling.
  2. The first start downloads and sets up what Resona needs (a private Python, FFmpeg, Deno, WebView2, libraries).
     A black window shows the progress and closes by itself. It happens once; internet is needed for it.
  Silent install:  Resona-Setup.exe /S   (/nodesktop = no desktop shortcut, /launch = start Resona afterwards)
  Uninstall:       Settings > Apps > Resona, or  "%LOCALAPPDATA%\Programs\Resona\Uninstall.exe"
  No installer wanted?  Run Resona.exe directly (same first-start setup), or install.bat (winget + local .venv).

HOW IT WORKS
  DOWNLOAD     paste one or more links (one per line) and press Download (or Ctrl+Enter).
  DOWNLOADED   only the songs you downloaded with Resona (a list the app keeps itself), newest first. Other files in
               the download folder are not shown. Right-click a track > "Remove from this list", or use "Clear list":
               the files always stay on disk. Use MY MUSIC for everything else.
  VIDEO        the Download page has a Music / Video switch. In Video mode paste links from YouTube, Vimeo, Behance,
               TikTok, X and any other site yt-dlp supports, and choose the highest resolution (Best, 4K ... 360p), the
               file type (MP4, MKV, WEBM) and whether to keep the sound. The same choices are in Settings > Downloads.
               In Accounts, Download on a track asks "Song or Video?" (SoundCloud has no video). Videos are saved in a separate folder (default Videos\Resona) and are
               listed in the VIDEO tab: search, sort, thumbnail with length and resolution; click one to open it in
               your default Windows video player, or show it in the folder / delete it.
  MY MUSIC     your own library: add any folders, they are scanned in the background and remembered.
               Sort by title, artist, album, date added, last modified, year, duration, size, bitrate,
               most played, recently played; ascending/descending; filter by favourites, format and folder;
               search; list or grid view. Handles thousands of tracks smoothly (tested with 3,346).
  ACCOUNTS     the tab after MY MUSIC: sign in to SoundCloud and YouTube Music, then browse your
               Liked songs and your playlists and play them in Resona's own player (bottom bar, side panel,
               full-screen player and mini player work exactly as for local files). Search inside a list, list/grid
               view, Play all, Shuffle, refresh. Right-click a track or a playlist: Play, Download (saves it to your
               download folder with cover art), Open on <service>. The heart marks a track as a favourite in Resona
               (kept locally; it does not change the like on the service).
               - SoundCloud and YouTube Music: press "Sign in": the official login page opens in your default web
                 browser (no embedded window). With Chrome, Edge, Brave, Opera or Vivaldi Resona opens
                 that browser in a clean temporary window, notices by itself when you are signed in, collects the
                 session and closes the window again (the temporary profile is deleted). With Firefox the page opens
                 in your normal Firefox and Resona reads Firefox's cookie store. With any other browser, sign in and
                 paste the sign-in in the box that opens ("Not connecting? Paste ... instead"). For SoundCloud you
                 can also paste just your profile link (soundcloud.com/your-name): you then get your public likes and
                 playlists without any sign-in. Your password is never seen by Resona; only the session is kept,
                 encrypted with Windows (DPAPI) in %LOCALAPPDATA%\Resona\services.dat.
               - Sign out any time from the service card; that deletes the saved session.
  DOWNLOAD     (0.8R) from 1 to 20 downloads at the same time (Settings > Downloads, default 3, changes apply at once).
  ONE TRACK    in Accounts every track has a download button (hover it on the grid), the side panel and the full-screen
               player show a Download button under the cover of a service track, and the right-click menu has it too.
               The song is saved with cover art like any download and appears in DOWNLOADED.
  QUEUE        side panel > "Next in queue": drag a track by its handle to reorder, x removes it.
  SLEEP TIMER  moon button in the bar / full-screen player: 15-120 minutes (the last 15 s fade out) or "End of this track".
  PLAYER       bottom bar with all controls; click the cover for the full-screen player (real waveform, click to seek).
  SIDEBAR      "Now playing" panel on the right: big cover, title, artist and details. Toggle it with the button
               at the bottom right.
  MINI PLAYER  Settings > "Mini player": when you minimise Resona a small always-on-top player appears at the bottom
               right of the screen, with the same theme colours, cover, play/pause, previous/next, favourite and a seekable bar.
               Drag it anywhere, pull its edges or corners to resize it (everything scales; tall shapes stack the cover on
               top). Position and size are remembered (Settings > "Reset mini player" puts it back). Its restore button
               brings the app back; its close button hides it until the next minimise.
  PLAYBACK     Settings > Playback: gapless playback (the next track is loaded in advance and starts on the exact
               moment), skip silence at the start and end (measured once by FFmpeg), crossfade 0-12 s (equal power)
               and volume normalisation (Quiet / Normal / Loud target). Normalisation only turns LOUD tracks down;
               quiet ones are never boosted, so nothing clips. Off by default.
  SETTINGS     the slider button opens a window: Appearance, Playback, Downloads, External players (the SoundCloud /
               YouTube Music sign-ins live here too), System, Updates & storage, About.
  TRAY         Settings > System: tray icon (next to the clock) with Show, Play / Pause, Previous, Next, Quit; and
               "Keep playing when the window is closed" (the close button hides Resona in the tray). Needs the small
               "pystray" library, which the first start installs by itself.
  UPDATES      Settings > Updates & storage. yt-dlp: checks PyPI once a day and installs quietly (used after the next
               start). Resona: put the "update address" there: either a GitHub repository (owner/name; Resona reads its
               latest release and the asset called ...Setup...exe) or the https address of a small latest.json:
                 {"version": "0.9R", "url": "https://.../Resona-Setup.exe", "sha256": "<64 hex>", "notes": "..."}
               New versions are downloaded in the background (https only, checked with sha256 when given) and you press
               "Restart and update": the installer runs silently, closes Resona, replaces it and starts the new one.
  KEYS         Space play/pause · Left/Right ±5 s · M mute · Esc closes menus / the full-screen player · Ctrl+Shift+D debug report.

THEMES AND LOOK
  22 colour themes plus "Auto" (23 choices in all; Auto takes its colours from the current cover). Newest: Amber (#FCA311),
  Lime (#CCFF33), Citrus (both), Navy (#002855), Cobalt (#003566) and Marine (amber + navy). The two navy colours are too dark
  to read as thin lines on black, so those themes use brighter tints of the same hue.
  Pure #000 background, glass on the header, bottom bar, toolbars and menus. Minimal: almost no frames. The only coloured
  outlines are the gradient hairlines of the header and player bar, the main play button, the cover of the playing track
  and the big cover in the side panel. Shapes: circles, soft squircles and pills.

TASK MANAGER
  Resona runs as "Resona" (own icon, name and publisher) instead of "Python". If Windows blocks the rename it
  falls back to the normal Python process and everything still works.

IF SOMETHING GOES WRONG
  - DEBUG BUTTON (0.8.1R): the bug icon next to the settings button (or Ctrl+Shift+D). Press it right after the problem:
    Resona gathers everything it noticed - errors of the program and of the window (with details), failed downloads
    and accounts, yt-dlp warnings, the last lines of its logs, the versions of Windows / WebView2 / FFmpeg / Deno /
    yt-dlp and your settings - into one report. The report is copied to the clipboard (paste it in the chat) and
    saved as a text file in %LOCALAPPDATA%\Resona\debug (Settings > Debug > "Show file"). You can read it in
    Settings > Debug before sending it: passwords, tokens, cookies, e-mail addresses and your Windows user name are
    removed, and nothing is sent anywhere by Resona itself. The red number on the bug is how many errors were
    caught since Resona started; "Clear" resets it; "Add a test error" checks that collecting works.
  - 0.8.36R: SoundCloud stays connected: its new sign-in gives a token that lasts about a day, and Resona now renews
    it by itself (like the SoundCloud website does) before it runs out, after a refused request and in the
    background. Sign in to SoundCloud once more after updating so Resona gets the renewal key.
  - 0.8.35R: updates come from the GitHub releases of Aeliok/Resona without any setting (Settings > Updates can still
    point to another source); "Check now" works out of the box.
  - 0.8.34R: no more black window after minimising: the page is hidden while the window is minimised and shown again
    on restore (as Microsoft asks for WebView2), so it draws at once instead of after a few seconds; the library
    refresh that runs when the window gets focus waits until the window is on screen.
  - 0.8.33R: a title or artist that does not fit (Now playing panel, bottom bar) scrolls to its end and back; grid
    covers are a little smaller; a grid cover slowly zooms in and out while the mouse is on it; the full-screen player
    shows the cover blurred behind its left half, fading out towards the middle (the sharp cover stays on top).
  - 0.8.32R: the tabs at the top are centred in the window; the account cards are centred; the big page titles are gone
    (the tab already says where you are); the Now playing background is ribbed glass without blur: every strip shows
    its own squeezed slice of the cover.
  - 0.8.31R: interface polish: the toolbars are centred; the bottom bar and its buttons are a little bigger and evenly
    spaced; Accounts: all controls share one height (the list picker was lower than the rest), the service search is one
    outlined box with its Search button inside, the list filter has a funnel icon, "Reverse order" is an icon; grid covers
    are a little smaller; the Now playing panel uses the cover as a blurred, ribbed-glass background.
  - 0.8.30R: Windows media controls: the title, artist and cover now reach Windows (0.8.29R showed "Unknown Title": reading the cover file
    failed and stopped the update; now a failing cover can no longer block the title).
  - 0.8.29R: when Resona publishes its own Windows media controls, the browser engine's anonymous media card ("A site is playing media",
    Microsoft Edge) is switched off at start, so YASB / the flyout only see Resona with title and cover. The first start after the update
    installs the winrt packages (see debug log "smtc: ..."); the card of the browser disappears from the second start.
  - 0.8.28R: WINDOWS MEDIA CONTROLS (SMTC). Resona now shows up as a real media player in Windows 11: the volume flyout, the lock screen,
    Bluetooth / keyboard media keys and apps like Wallpaper Engine, YASB or Rainmeter see its title, artist, album, cover, position and
    the Play / Pause / Previous / Next / seek buttons. New module rs_smtc.py (uses the winrt-* Python packages, installed automatically
    the first time). Settings > System > "Windows media controls" turns it off. tests\test_smtc.py tests the logic with fake WinRT modules.
  - 0.8.27R: the Mica / Acrylic window material of 0.8.26R was removed again (back to the 0.8.25R look).
  - 0.8.25R: new icon (orbit, full version: a thick ring of coloured bars with a star, filling the whole round disc), the same picture at every
    size: window, taskbar, tray, installer, shortcuts, Explorer.
  - 0.8.22R: the coloured hairlines around covers (and the play button, the bar line) are now a whole number of screen pixels wide
    (about 2 px), so they are smooth instead of jagged on 4K / scaled screens.
  - 0.8.21R: third icon (eclipse, transparent background). The header shows only the name (no logo picture). Bigger covers and titles in
    the list view. Streaming from SoundCloud / YouTube Music now always asks for the highest bitrate the service offers (downloaded files
    play the original file). Full-screen player: the cover frame follows "Round covers"; the waveform retries a few times when the first
    attempt fails (it used to stay flat until the next track).
  - NEW ICON, ROUND COVERS, FOLDING PLAYER BAR (0.8.20R): new app icon everywhere (window, tray, installer, header). Settings > Appearance has two
    new switches: "Round covers" (covers as circles) and "Shrink the player bar when idle" (after a few seconds without moving the mouse the bar
    folds down to a thin strip; moving the mouse to the bottom of the window opens it again). Both are off by default. The grid view now has
    bigger covers and bigger titles.
  - SEARCH, MODULES, WINDOWS CHECK (0.8.19R): in Accounts (SoundCloud / YouTube Music) there is a search box + button: it searches the
    service itself and shows the tracks as a normal list (play, download, "load more"). The list filter was renamed "Filter this list".
    The two big files were split into small modules: app.py (start), rs_core / rs_debug / rs_settings / rs_util / rs_library / rs_media /
    rs_update / rs_win / rs_api (the app) and sv_base / sv_browser / sv_soundcloud / sv_ytmusic / sv_hub (the services). services.py is gone.
    Sign-ins stay saved (encrypted with Windows DPAPI) until you press Sign out. New: Controllo-Windows.bat runs tests\windows_check.py
    (libraries, WebView2, vault, network, backend tests) and writes Controllo-Windows.txt; add --finestra to also open a test window.
  - SOUNDCLOUD "CONTINUE WITH GOOGLE" (0.8.18R): in Resona's sign-in window the pop-up of that button (it showed "enable pop-ups" and a
    Windows "get an app to open 'about'" box) is now opened by the web view itself, so the page and its pop-up stay connected.
  - MINI PLAYER VOLUME, SIGN-IN IN RESONA'S OWN WINDOW (0.8.17R): the mini player has a volume slider (and a mute button) between Next
    and the heart; it follows the main window. SoundCloud and YouTube Music now open their login page in a window of Resona itself
    (no outside browser, no debugging port, which is what Google was refusing). If Google still refuses it, Resona falls back to a
    normal browser window as before. Not testable outside Windows: if it fails, send the Debug report.
  - SPOTIFY ACCOUNT REMOVED, SOUNDCLOUD SIGN-IN (0.8.16R): the Spotify sign-in (tab card, own Client ID, "Add link" playlists) and all
    the code around it are gone. Pasting a Spotify track / album / playlist link in Get still downloads it. A failed SoundCloud or
    YouTube Music sign-in now leaves its error on the panel with a "Try again" button; the app no longer polls SoundCloud every
    second with a guest token, and a guest token is not kept.
  - YOUTUBE MUSIC SIGN-IN FIX (0.8.15R): YouTube refused the sign-in with HTTP 413 because Resona sent dozens of useless ST-* cookies. They are no longer sent.
  - YOUTUBE MUSIC SIGN-IN CHECK (0.8.14R): right after the sign-in Resona asks YouTube who you are. If YouTube refuses, the error now
    says why (HTTP status and the start of its answer) instead of showing a connected account that does not work.
  - PLAYLISTS REMOVED (0.8.14R): the own-playlists feature (tab, "Add to playlist", "Save as a playlist", playlists.json) is gone.
    An old playlists.json in the Resona folder is simply ignored. Playlists of SoundCloud / YouTube Music stay in Accounts.
  - SPOTIFY LIMIT AND LINKS (0.8.14R): after Spotify answers "too many requests" Resona stops asking for a while (no more
    8-second waits on every click). "Add link" now also understands the Share links of the phone app (spotify.link/...)
    and says exactly what is wrong when you paste a song, artist or library link instead of a playlist or album.
  - FASTER START OF SPOTIFY SONGS, REVERSE ORDER (0.8.9R): Spotify keeps its audio, so each song is matched to a
    YouTube video (a search that takes seconds). Resona now remembers the match (file ytmap.json in %LOCALAPPDATA%\Resona),
    prepares the first songs of a list when it opens, the song under the mouse after a moment, and the next ones in the
    queue. A song you never played or pointed at still needs the first lookup. "Reverse order" in the bar of the Accounts
    lists flips the order (Spotify playlists have the newest songs at the end; the choice is kept). Linked playlists show
    at most the first ~100 songs: that is all Spotify's public page gives; the API (sign-in with your own Client ID)
    is the only way to get all of a longer list.
  - SPOTIFY PROFILE, COVERS, SONGS THAT DID NOT PLAY (0.8.8R): pasting a profile link (open.spotify.com/user/...) in
    "Add link" adds all the public playlists of that profile (Spotify's web pages do not list them, so this one step
    uses your Spotify sign-in; the tracks of every list are then read from the public pages). Songs of linked playlists
    now get their cover art (asked to Spotify when the cover is shown). A song whose audio address was refused (HTTP 403)
    is now downloaded by yt-dlp and played from the file instead of failing. Linked playlists show up to the first
    100 songs of a list (what Spotify's public page gives).
  - TWO GOOGLE ACCOUNTS (0.8.6R): your browser keeps all the Google accounts you are signed in to, and Resona gets them
    all; it used the first one. In Accounts > YouTube Music > Disconnect menu > "Switch Google account" you now choose
    which one Resona uses (the choice is kept). Since 0.8.7R this choice also opens by itself right after a sign-in when
    several Google accounts are found. The first account of the list is not necessarily the one shown on the website.
  - SPOTIFY WITHOUT SIGNING IN (0.8.5R): Accounts > Spotify > "Add link": paste the link of a PUBLIC playlist or album
    (open.spotify.com/playlist/... or /album/..., several at once is fine; Spotify's own lists like Today's Top Hits
    work too). Resona reads the public page of Spotify, so it does not use your account and the sign-in's request
    limit does not apply. Private lists cannot be read this way; "Add a playlist link" in the menu of the Spotify
    library adds more; "Disconnect" removes them. If Spotify changes its page, Resona says so (send the Debug report).
  - SPOTIFY "API RATE LIMIT EXCEEDED" (0.8.4R): the built-in Spotify sign-in is shared by many people and Spotify can
    limit it. Resona now keeps the sign-in even if that happens right after logging in, and says what to do: wait a few
    minutes, or use your own Client ID (Settings > Accounts > Spotify > Advanced), which has its own limit.
  - "CERTIFICATE_VERIFY_FAILED" / accounts that seem to disconnect after restarting (0.8.3R): an antivirus or network
    filter that inspects secure connections made Resona distrust the connection. Resona now uses the Windows certificate
    store (library "truststore", installed automatically at the first start after updating), and a network or
    certificate problem is no longer reported as "session expired": your sign-ins are kept and the message says what
    is wrong. If it still appears, press the Debug button and send the report.
  - GOOGLE / YOUTUBE MUSIC SAYS "THIS BROWSER IS NOT SECURE" or "NOT TRUSTED" (0.8.2R): Resona signs in through a separate,
    clean browser window; Google sometimes refuses it. Resona now notices the refusal by itself and opens a normal
    window of your default browser instead (nothing to do but sign in there; the window closes by itself once YouTube
    Music shows, or close it yourself). The choice is remembered. If it did not switch by itself, press "Google says the
    browser is not secure or trusted? Use a normal browser window" under the Sign in button (Accounts > YouTube Music).
    The last way out is always "Not connecting? Paste cookies instead". If it still fails, press the Debug button and
    send the report: it says which page refused the window and which browser was used.
  - If Resona does not even open, send the files install.log, app.log and crash.log from %LOCALAPPDATA%\Resona.
  - Resona.exe --repair   (Command Prompt) reinstalls the private Python, libraries, FFmpeg and Deno.
  - Logs: %LOCALAPPDATA%\Resona (install.log, app.log, crash.log).
  - Your settings, favourites and play counts live in %LOCALAPPDATA%\Resona and survive updates. Upgrading from
    an older version removes the old .venv folder and downloads the private Python once.
  - The Downloaded tab starts empty after updating to 0.5R (earlier versions did not record what they downloaded);
    new downloads fill it. To play older files, add their folder in My Music.
  - Windows SmartScreen may warn about an unsigned program: "More info" -> "Run anyway".

NOTES
  - ACCOUNTS uses unofficial routes for SoundCloud and YouTube Music (the same ones their websites use), so they
    can stop working when those services change something and may go against their terms of use: use it for your
    own account, at your own risk. Playback of remote tracks has a short start delay while the stream is looked up
    (the next track is prepared in advance); the waveform of remote tracks is flat.
  - Spotify links give only title and artist (albums and playlists included); the audio is looked up on YouTube,
    so the result depends on what is found there.
  - Only download content you have the right to download.
  - UI font: Archivo (SIL Open Font License), embedded - see the "licenze" folder.
  - Sources: launcher\ (Go, Resona.exe) and installer\ (Go, Resona-Setup.exe). Rebuild with Go 1.21+ using
    GOOS=windows; copy Resona.exe into installer\payload\ before building the installer.
