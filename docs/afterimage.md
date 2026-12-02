# Afterimage for REAPER

Afterimage remembers a stereo phrase at its project position. Replay the phrase after a mix or arrangement edit and you can hear where the two passes diverge.

## Install

1. In REAPER, choose **Options → Show REAPER resource path in explorer/finder**.
2. Copy **Afterimage.jsfx** into the **Effects** folder. In the FX browser, press **F5** to refresh the list.
3. Insert **JS: Afterimage - phrase change monitor** after the processing you want to compare. Use the master track to compare the whole mix.

## Try one edit

1. Park the cursor just before a phrase and click **Arm new pass**. Press Play. Capture ends when you stop, loop back, click **Finish capture**, or reach the capture limit. The default is 12 seconds. Arming during playback starts capture at the next audio block.
2. Bring one instrument up a few decibels for a single note. Return to the same project position and play.
3. Choose **Changed moments** to hear the current mix around that note. Orange bars mark parts of the phrase where the measured change crossed your threshold. Lower the threshold to hear smaller edits.
4. Choose **Difference** to isolate the audio introduced or removed by the edit. **Remembered** plays the original pass. **Current** returns to ordinary monitoring.

The difference signal is the current stereo input minus the captured stereo input, played at half gain. A new note and a removed note both produce a difference. If an edit removes all sound at one point, use **Difference** or **Remembered** to hear what disappeared.

## What the display keeps

Each bar records the strongest relative change since the playhead last entered that part of the phrase, so if you replay just the ending, the earlier bars still show your previous pass. The reference lives in memory. A new capture replaces it. Closing the project, removing the instance, or changing sample rate clears it.

Keep the timing fixed. Moving an item or changing plug-in latency can light up the whole phrase. If a synth chooses a different sample every time you play a note, render that part to audio before you capture a reference so you can separate your edit from the instrument’s own variation.

Return to **Current** or bypass Afterimage before exporting your mix. The three comparison modes go silent outside the captured phrase.
