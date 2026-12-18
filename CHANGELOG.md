# Changelog

All notable changes to Frame Energy Art. Versions 1.1.0 to 1.2.0 were released
on 11 and 12 October 2026.

## 1.5.0 (not released yet)

### New

- **Fit to your picture** in Configure: move the date, the row of values and
  the weather with sliders, or switch the date off. Choose the size of the
  icons and the numbers, the tone of the text (including light text for dark
  pictures), the glow, your own font and the style of the forecast clouds.
  Nothing can leave the picture, and **Restore the original look** puts it
  all back. The new picture reaches the TV a few seconds after you save.

### Fixed

- The picture reaches the TV more often. Sometimes the TV accepts the
  connection but its Art Mode does not answer. Before, an update then waited
  two minutes and failed. Now it connects again, up to three times, and only
  then gives up.
- The error on the status sensor says what the TV sent ("the TV sent:
  nothing" or which messages), and a TV that cannot be reached at all is
  named as such ("The TV could not be reached at ...").
- The log is quiet: one warning when the TV stops taking pictures and one
  when it takes them again, instead of a long error on every update.
- The sun in the forecast is a small muted gold sun again, with smooth
  edges, not a dark blot.

### Changed

- The house, battery and sun icons and the car letters are smaller, and the
  battery is less tall, so they no longer look stretched.
- The numbers (kW, %, temperature) are smaller and a little lighter. The
  labels under them are smaller too, so the number leads and the row does
  not look stretched. If you liked the old size, choose **Larger** for the
  icons and the numbers in Fit to your picture.
- The date has a quieter tone, between the numbers and the labels, so it no
  longer looks like a different font.
- The painting's brush strokes show lightly inside the letters, as if the
  text were painted on the same canvas.
- README: support buttons for Ko-fi, EDF Energy and Axle Energy at the top
  and in "Support the project".
- HACS installs from the repository, not from the release zip. Nothing
  changes for you; the zip is still attached to every release for manual
  installs.
- Text takes its colour from the painting: each letter is the colour of the
  picture right behind it, only darker. Over a warm sky it is warm, over a
  blue sky it is bluish, and it works the same on your own background.
- Everything is quieter: numbers are lighter, and labels, the car monograms
  (T, H) and the house and battery icons sit close to the painting. You see
  the picture first and find the numbers when you look for them.
- The sun icon is a muted gold, so it no longer outshines the painting.
- Forecast clouds are soft brush strokes with no outline. Their tone shows
  the weather: light for cloudy, darker for rain, darkest for thunderstorms.
  The sun has a muted gold wash.
- "%" and "kW" are smaller and lighter than the numbers, like "°C".
- README: personal referral links for Axle Energy and EDF Energy in
  "Support the project", marked as referral links.

## 1.4.3

### Changed

- The picture looks like a painting again. The forecast panel from 1.4.2 is
  gone.
- New font: EB Garamond, a classic book serif. It is lighter than DejaVu
  Serif and sits better in the painting. Numbers stay clear.
- All weather now sits in the sky: the current weather and the four-day
  forecast are under the top row on the right. The landscape below the
  horizon stays clean.
- The current weather has no icon any more, only the temperature and a word
  ("11°C, Rain"). The forecast uses thin outline icons.
- Text is printed into the painting: a warm umber colour, a soft glow behind
  it, and the canvas texture shows through the letters.
- Labels, "Not charging" and the car monograms (T, H) are a lighter tone, so
  the numbers lead. Both monograms are the same size.
- The house icon is an outline, like the battery. The lines between columns
  are gone.
- The degree sign and unit are one small raised mark ("11°C").

## 1.4.2

### Changed

- The weather forecast (next four days) now sits on a soft, semi-transparent
  paper-coloured panel, so the small icons and temperatures stay readable
  over a bright sky.
- The temperature unit now follows the degree sign ("6°C") instead of
  standing on its own at the right edge.

## 1.4.1

### New

- Translations of the setup and settings screens: Ukrainian, Estonian,
  German, French, Spanish and Polish. They are AI-assisted. If a text sounds
  wrong, please open an issue.

### Changed

- README: Home Assistant 2026.11 and newer has HACS built in as the
  **Marketplace**. The install section now says so.

## 1.4.0

### New

- Russian translation of the setup and settings screens.
- `examples/dashboard-card.yaml`: a dashboard card with the status sensor and
  a **Paint and show now** button.

### Changed

- README: the install section now starts with finding Frame Energy Art by
  search in HACS. The custom repository steps stay as a fallback.

### Fixed

- The README no longer lists the update interval as a plan. It is already a
  setting.

## 1.3.2

### Fixed

- **List TV pictures** now waits up to 60 seconds for the answer, because
  older Frames can be slow.
- If the TV never answers, the log now shows what the TV sent instead.
- **Delete TV pictures** now writes the result for every ID to the log.

## 1.3.1

### New

- **List TV pictures** (`frame_energy.list_images`): shows the pictures in My
  Photos with their IDs. Nothing is changed.
- **Delete TV pictures** (`frame_energy.delete_images`): deletes only the IDs
  you enter. Useful on older Frames that can't delete pictures from the TV
  menu or SmartThings.

### Fixed

- An old picture the TV refuses to delete is no longer retried forever. After
  ten refusals in a row it is dropped with a warning, and the error on the
  status sensor goes away.

## 1.3.0

### New

- The picture updates by itself, every 15 minutes by default. Change it in
  **Configure → Update the picture by itself**: 5, 10, 15, 30 or 60 minutes,
  or Manual. Updates run on the clock and start one minute after Home
  Assistant starts. An automation is no longer needed.
- An update is skipped if a picture was made less than half an interval ago,
  so an old automation and the built-in updates do not upload twice.
- Integration icon.

### Fixed

- If the TV kept the connection open but never answered (for example while an
  **Allow** message waited on the screen), an update could hang for minutes.
  Now the connection is closed when the two minutes are over, and the error
  says to look for an Allow message on the TV.

### Changed

- Ready for the HACS default store: issue tracker link in the manifest and
  automatic Hassfest, HACS and test checks on GitHub.
- Every release now has a `frame_energy.zip` file. HACS installs from it.
- If you use the example automation, either turn it off or set the update
  setting to Manual.

## 1.2.1

### Fixed

- An update that got stuck while talking to the TV could block all later
  updates for hours. The picture stayed old and the log showed nothing. Now the
  whole talk with the TV is limited to two minutes, and a stuck update ends
  with an error.
- If an upload is stopped or cut off after the TV has confirmed the picture,
  its ID is kept. The picture is deleted at a later update and does not stay on
  the TV.

### Changed

- The example automation uses `mode: restart` instead of `mode: single`. If you
  copied the old example, change the mode.
- New troubleshooting entry for a picture that stops updating.

## 1.2.0

- The Tuscan painting is built into the integration, so it works right after
  installation.
- One car or no car: an empty column is not drawn and the row is centred.
- Optional "Show update time" (off by default).

## 1.1.2

- If the connection drops after the TV confirms a picture, its ID is still
  saved, so the picture can be deleted later.
- Old pictures that could not be deleted are never forgotten. Up to 5 are
  tried per update and the rest wait.
- The last delete problem is shown on the status sensor.
- Docs: pairing text, background picture steps, local and cloud data, LG not
  supported yet.

## 1.1.1

- A new picture no longer switches the TV to Art Mode while someone is watching
  TV. It is shown at once only if Art Mode is already on.

## 1.1.0

First public version.

- Own connection to Samsung The Frame. No other integration is needed.
- The TV confirms every picture before it counts as delivered.
- Only the previous picture from this project is deleted, so pictures do not
  pile up on the TV. Personal photos are never touched.
- Car names, monograms and the text under the weather are set in the form.
- Configure button to change sensors, names and the TV without removing the
  integration.
- No clock on the picture, so it looks like a painting.
