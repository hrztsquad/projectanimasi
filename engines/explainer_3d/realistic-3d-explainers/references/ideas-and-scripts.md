# Ideas and scripts

## What this format is good at

A photoreal "how it works" explainer: a real object in a real, sunlit place, then the camera goes **inside**
(through the casing, down to molecules, into the signal) and shows the hidden mechanism with glowing,
physically honest visuals, then comes back out for the payoff. Narrated, captioned, 20-60 s, 16:9
(YouTube, website, course, LinkedIn) or 9:16 (Shorts, Reels, TikTok).

The best topics have all three:
1. **A hero object people own or see daily** (microwave, Wi-Fi router, fridge, phone camera, induction hob,
   noise-cancelling headphones, a lock, an LED bulb, a smoke detector, a battery, a contact lens, a QR code
   scanner, a lift, a jet engine, a heart, a leaf).
2. **An invisible mechanism that can be drawn honestly in 3D** (waves, fields, molecules, current, light,
   pressure, heat, gears behind a cover, chemical change).
3. **A surprising one-line answer** ("it just wiggles water", "the glass only lets half the light through",
   "a magnet chases the metal around the pan").

Avoid topics with no physical object (economics, history narratives) - pitch them to a different skill.
Avoid anything needing realistic people on screen: this look has no human characters (hands at most,
and only if you can build them convincingly; better to avoid).

## The 10-idea reply

Number 1-10. Mix everyday tech, home appliances, the body, nature and big machines unless the user named
a niche. For each idea:

- **Title** (3-8 words, a curiosity gap): "How a Microwave Heats Without Fire", "Why Your Phone Charges Without Wires".
- **Hook line**: the first spoken sentence, a question or a flat surprising claim, 6-12 words.
- **The world**: one line - the real place and hero object, and the inside view
  (for example "sunny kitchen, microwave -> magnetron, waveguide, water molecules flipping").
- **The money shot**: the single most striking image of the video (the reason to watch).
- **Best length**: 20, 30, 45 or 60 s.
- **Fact status**: checked / needs a check. Check the key facts with a web search before pitching anything
  as true (frequencies, sizes, speeds). Never repeat a popular myth as fact ("microwaves cook from the inside out").

End with: reply with a number, "more ideas", or your own topic.

## Length

Ask with AskUserQuestion: 20 s / 30 s / 45 s / 60 s, the idea's best length first, marked "(Recommended)".
A calm narrator (a person reading, ElevenLabs at speed 1.0) says about **2.6 words per second**:

| video | words | lines (= shots, roughly) |
|---|---|---|
| 20 s | 45-50 | 4-6 |
| 30 s | 70-78 | 6-8 |
| 45 s | 108-118 | 8-11 |
| 60 s | 145-155 | 11-14 |

`python <skill>/scripts/check_script.py <project> --target 30` counts words per line, estimates the length
and flags problems. Stay within about -8 % / +6 % of the target.

## Script structure

- **Hook (line 1)**: the question or claim. It must make sense with the sound off, so the first shot shows the object.
- **Where (line 2)**: name the part that does the work ("Inside, a magnetron turns electricity into invisible microwaves.").
- **How (middle lines)**: one step of the mechanism per line, in the order it happens, each something the
  camera can show. Use concrete verbs: race, bounce, flip, twist, squeeze, glow, spin.
- **So what (second to last)**: the effect you can feel or see (heat, a picture, a sound).
- **Payoff (last line)**: a short, quotable answer that echoes the hook ("Ding! Dinner, cooked by wiggling water.").

## Line rules

- **One line in script.txt = one caption group** (shown word by word, wraps to two rows) and usually one shot.
  Keep lines 6-20 words; split longer ones at a natural pause.
- Spoken English with contractions. Write numbers the way they are said ("two point four five gigahertz",
  "five billion times a second"), never digits or symbols.
- No stage directions, brackets, headings or emoji in the spoken text. No em dashes: use commas and full stops.
- Say "about" for rounded numbers. If a size or speed is exaggerated on screen, a corner label will say so
  ("SHOWN ABOUT 1 BILLION TIMES SLOWER"); the script doesn't need to.
- Write for a curious 14-year-old: no jargon without a picture of it.

## The script reply (end of the scripting step)

1. A short **shot plan**: a table with line number, the line, and what the viewer sees (place, camera move, effect).
2. The **spoken script in one copyable code block**, exactly as in script.txt, one line per line.
3. Word count and estimated length.
4. Facts checked, and anything not checked.
5. The voiceover options (see `voiceover.md`): record it yourself, generate it on ElevenLabs, or ask for the free voice.
6. The ask: **"Upload the voiceover here when it's ready and I'll make the video."**
