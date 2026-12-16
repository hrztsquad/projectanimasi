# Voiceover: what to tell the user, and what to do with the file

Give the user all three options after the script, in this order, briefly.

## Option A - ElevenLabs (best quality without recording)

Tell the user:
1. Open ElevenLabs -> **Text to Speech**. Paste the script **exactly** as written (keep the line breaks: each one
   becomes a natural pause, which is where the cuts land).
2. **Voice**: a calm, clear narrator. In the Voice Library, filter by use case "Narration" or "Informative / Educational";
   pick a voice that sounds like a documentary or explainer, not a radio ad.
3. **Model**: the most natural stable model on offer (Multilingual v2 is the safe choice; the newest expressive
   model can sound better but varies more between takes).
4. **Settings**: Stability about 50 %, Similarity about 75 %, Style 0-15 %, Speaker boost on, Speed 1.0
   (0.95-1.05 to nudge the length).
5. Generate, listen once, regenerate any line that sounds odd, then **download as MP3** (44.1 kHz, 128 kbps or higher).
   One file for the whole script is best; separate files per line are fine too.
6. Upload the file here.

## Option B - Record it yourself

Tell the user:
- A phone voice-memo app is fine. Quiet room with soft furnishings (a wardrobe full of clothes is a great booth),
  phone 15-20 cm from the mouth, slightly to the side, airplane mode on.
- Read each line as its own sentence with a short breath between lines. Calm, warm, a little slower than talking.
- Fluffed a line? Pause, and read the **whole line** again. Then either trim the bad take before uploading, or
  record line by line into separate files and upload them all (they are joined in order automatically).
- Upload the file(s) here: m4a, mp3, wav, ogg and flac all work. Silence at the start and end is trimmed automatically.

## Option C - Free voice (no account)

If the user doesn't want to record or use ElevenLabs, generate one:
`python <skill>/scripts/free_voice.py <project> --voice en-US-AndrewNeural [--rate +5%]`.
Good voices: en-US-AndrewNeural (warm), en-US-BrianNeural, en-US-AvaNeural, en-US-EmmaNeural, en-GB-RyanNeural,
en-GB-SoniaNeural. `--list en-` shows all. It sounds clearly synthetic next to ElevenLabs; say so.

## When the file arrives

Uploads reach you in one of these ways. Find the file before anything else:
1. A path in the user's message (an attachment the app saved, or a path they pasted). Use it.
2. A file they dropped into the project folder.
3. Their Downloads folder: the newest audio file (mp3, wav, m4a) from the last hour or so. Confirm the name with the
   user if there is any doubt (two candidates, or an old file).
If you can't find it, ask for the path. Never guess between two different takes.

Then run:
```
python <skill>/scripts/voice_in.py "<audio file>" [more files...] <project> --target <seconds>
```
It writes `build/voice.mp3` (trimmed, mono) and `build/words.json` (every script word with its start and end time),
and prints a line table and the resulting video length.

Read the output:
- **"aligned ... 9x% exact"**: normal. Captions use the script's spelling; timing comes from the recording.
- **NOTE some words differ**: small ad-libs. Fine. If the speaker reworded whole lines, rerun with
  `--use-transcript` (script.txt is rebuilt from the recording; the old one is kept as script.orig.txt), then check
  the spelling of names and numbers in the new script.txt.
- **WARNING less than 60 %** (exit code 3): wrong file, or a different script. Ask the user before going on.
- **video length**: the video follows the voice. If it is more than about 12 % off the target, tell the user
  (a long read is fine; offer a faster ElevenLabs speed if they care about the exact length).
- **"speech model not found"**: timing is estimated (line cuts fine, single words looser). Run setup to fix.

Never edit, speed up or pitch-shift the voice itself. Only silence at the very start and end is trimmed.
