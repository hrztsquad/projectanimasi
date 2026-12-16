import os
import math
import subprocess
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, filtfilt

from timeline import TOTAL_DURATION

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SR = 44100


def lowpass(sig, cutoff, order=3):
    b, a = butter(order, cutoff / (SR * 0.5), btype="low")
    return filtfilt(b, a, sig)


def bandpass(sig, lo, hi, order=3):
    b, a = butter(order, [lo / (SR * 0.5), hi / (SR * 0.5)], btype="band")
    return filtfilt(b, a, sig)


def add_heartbeat_pulse(bed, bt, amp, n):
    """Crisp dual-pulse cinematic Lub-Dub heartbeat (sub-thump + transient chest punch)."""
    for offset, f_sub, f_atk, dur, ratio in [
        (0.00, 55.0, 135.0, 0.14, 1.00),
        (0.19, 44.0, 110.0, 0.16, 0.78),
    ]:
        i0 = int((bt + offset) * SR)
        ln = int(dur * SR)
        if 0 <= i0 and i0 + ln < n:
            lt = np.arange(ln, dtype=np.float32) / SR
            env_sub = np.exp(-lt * 19.0) * np.sin(np.pi * lt / dur)
            env_atk = np.exp(-lt * 34.0) * np.sin(np.pi * lt / dur)
            pulse = 0.72 * env_sub * np.sin(2 * np.pi * f_sub * lt) + 0.28 * env_atk * np.sin(2 * np.pi * f_atk * lt)
            bed[i0:i0 + ln] += amp * ratio * pulse


def add_suara_ketukan_cepat(bed, seg_start, seg_end, gain=0.12, interval=0.24, n=None, rng=None):
    """Rapid tapping / panicked footsteps sound ('suara ketukan cepat': 180-1400 Hz bandpass)."""
    if n is None:
        n = len(bed)
    if rng is None:
        rng = np.random.default_rng(204)
    step_t = seg_start
    while step_t < seg_end:
        i0 = int(step_t * SR)
        ln = int(0.08 * SR)
        if 0 <= i0 and i0 + ln < n:
            lt = np.arange(ln, dtype=np.float32) / SR
            thud = bandpass(rng.normal(0.0, 1.0, ln).astype(np.float32), 180.0, 1400.0, order=2)
            bed[i0:i0 + ln] += thud * np.exp(-lt * 35.0) * gain
        step_t += interval


def add_kuntilanak_distant(bed, start_s, dur_s, gain, n, seed=666):
    """Synthesize distant eerie haunting female ghost wail/giggle (sayup-sayup) with forest echo."""
    i0 = int(start_s * SR)
    ln = min(n - i0, int(dur_s * SR))
    if ln <= 0:
        return
    rng_k = np.random.default_rng(seed)
    lt = np.arange(ln, dtype=np.float32) / SR

    # Breathy ghostly carrier + multi-formant eerie vocal resonance descending slowly
    pitch_glide = 610.0 - 110.0 * (lt / max(0.1, dur_s)) + 28.0 * np.sin(2 * np.pi * 5.8 * lt)
    phase = 2 * np.pi * np.cumsum(pitch_glide) / SR
    voice = (
        0.50 * np.sin(phase)
        + 0.30 * np.sin(2.0 * phase + 0.4)
        + 0.18 * np.sin(3.9 * phase + 1.1)
        + 0.22 * bandpass(rng_k.normal(0.0, 1.0, ln).astype(np.float32), 700.0, 2900.0, order=2)
    )
    # Tremolo eerie laugh/wail bursts (~5.6 Hz) + overall swell envelope
    tremolo = np.clip(0.35 + 0.65 * np.sin(2 * np.pi * 5.6 * lt), 0.0, 1.0) ** 1.4
    overall = np.sin(np.pi * np.clip(lt / max(0.1, dur_s), 0.0, 1.0)) ** 0.75
    wail = bandpass(voice * tremolo * overall, 450.0, 3200.0, order=2)

    # Multi-tap forest reverb / distant echo tail (sayup-sayup!)
    echo = np.copy(wail)
    for d_s, dec in [(0.22, 0.52), (0.48, 0.32), (0.80, 0.18)]:
        d_idx = int(d_s * SR)
        if d_idx < ln:
            echo[d_idx:] += wail[:ln - d_idx] * dec

    bed[i0:i0 + ln] += gain * echo


def add_eerie_horror_braam(bed, start_s, dur_s=5.8, gain=0.38, n=None, seed=639):
    """Cinematic eerie horror braam: sub-bass + detuned dissonant low brass + metallic breath reverb."""
    if n is None:
        n = len(bed)
    i0 = int(start_s * SR)
    ln = min(n - i0, int(dur_s * SR))
    if ln <= 0:
        return
    rng_b = np.random.default_rng(seed)
    lt = np.arange(ln, dtype=np.float32) / SR
    f_bend = 46.2 * (1.0 - 0.04 * (lt / max(0.1, dur_s)))
    phase = 2 * np.pi * np.cumsum(f_bend) / SR
    brass = (
        0.55 * np.sin(phase)
        + 0.36 * np.sin(phase * 1.50 + 0.2)
        + 0.30 * np.sin(phase * 2.00 + 0.4)
        + 0.24 * np.sin(phase * 2.08 + 0.9)
        + 0.20 * np.sin(phase * 3.00 + 0.3)
        + 0.16 * np.sin(phase * 3.14 + 1.4)
    )
    brass = lowpass(np.tanh(brass * 2.2), 920.0, order=2)
    env = np.clip(lt / 0.22, 0.0, 1.0) * np.exp(-lt * 0.55)
    breath = bandpass(rng_b.normal(0.0, 1.0, ln).astype(np.float32), 650.0, 2600.0, order=2) * 0.12
    core = (brass + breath) * env
    reverb = np.copy(core)
    for d_s, dec in [(0.20, 0.45), (0.45, 0.28), (0.78, 0.16)]:
        d_idx = int(d_s * SR)
        if d_idx < ln:
            reverb[d_idx:] += core[:ln - d_idx] * dec
    bed[i0:i0 + ln] += gain * reverb


def generate_horror_bed():
    """Synthesize a cinematic Indonesian folk-horror ambience & SFX bed synced to timeline."""
    n = int(TOTAL_DURATION * SR)
    t = np.arange(n, dtype=np.float32) / SR
    rng = np.random.default_rng(1998)
    bed = np.zeros(n, dtype=np.float32)

    # 1. Continuous eerie dark night sub-bass drone (52Hz + 78Hz slow beating)
    drone = (
        0.55 * np.sin(2 * np.pi * 52.0 * t + 0.3 * np.sin(2 * np.pi * 0.08 * t))
        + 0.30 * np.sin(2 * np.pi * 77.7 * t)
        + 0.15 * np.sin(2 * np.pi * 104.2 * t)
    )
    # Modulate drone intensity: louder during night/pacilingan/ghost reveal
    drone_env = np.full(n, 0.045, dtype=np.float32)
    for s0, s1, gain in [
        (0.0, 19.7, 0.06),
        (66.0, 105.2, 0.065),
        (153.5, 230.6, 0.075),
        (283.4, 364.6, 0.095),
        (364.6, 428.6, 0.14),
        (428.6, 443.5, 0.08),
    ]:
        i0, i1 = int(s0 * SR), min(n, int(s1 * SR))
        drone_env[i0:i1] = gain
    drone_env = lowpass(drone_env, 1.5, order=2)
    bed += drone * drone_env

    # 2. Night wind & bamboo rustling (bandpassed pink-ish noise with slow gusts)
    white = rng.normal(0.0, 1.0, n).astype(np.float32)
    wind = bandpass(white, 220.0, 950.0, order=2)
    gust = 0.55 + 0.45 * np.sin(2 * np.pi * 0.11 * t + 1.2) * np.sin(2 * np.pi * 0.043 * t)
    bed += wind * gust * 0.032

    # 3. Subtle tropical night crickets (4.1 kHz & 4.4 kHz pulsed chirps in outdoor scenes)
    crickets = np.sin(2 * np.pi * 4180.0 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 24.0 * t))
    chirp_gate = (np.sin(2 * np.pi * 1.15 * t) > 0.35).astype(np.float32)
    crickets = crickets * chirp_gate * 0.011
    # Mute crickets indoors (wedding house & Tamat)
    for s0, s1 in [(31.9, 47.3), (245.1, 283.4), (443.3, TOTAL_DURATION)]:
        crickets[int(s0 * SR):min(n, int(s1 * SR))] = 0.0
    bed += crickets

    # 4. Old 1998 car engine low rumble during driving scenes
    engine = lowpass(rng.normal(0.0, 1.0, n).astype(np.float32), 140.0, order=2)
    engine += 0.35 * np.sin(2 * np.pi * 64.0 * t)
    car_env = np.zeros(n, dtype=np.float32)
    for s0, s1, g in [(0.0, 19.7, 0.035), (66.0, 105.2, 0.055), (128.1, 171.0, 0.035), (235.0, 245.5, 0.05)]:
        car_env[int(s0 * SR):min(n, int(s1 * SR))] = g
    car_env = lowpass(car_env, 2.0, order=2)
    bed += engine * car_env

    # 5. Mysterious eerie shadow-whoosh / low gust as Aji fades into dark bushes (191.0 - 204.0s)
    i0_w = int(191.0 * SR)
    ln_w = min(n - i0_w, int(13.0 * SR))
    if ln_w > 0:
        lt_w = np.arange(ln_w, dtype=np.float32) / SR
        whoosh_noise = bandpass(rng.normal(0.0, 1.0, ln_w).astype(np.float32), 140.0, 520.0, order=2)
        env_w = np.sin(np.pi * lt_w / 13.0) ** 1.1
        sub_w = 0.35 * np.sin(2 * np.pi * (48.0 + 10.0 * np.sin(2 * np.pi * 0.25 * lt_w)) * lt_w)
        bed[i0_w:i0_w + ln_w] += env_w * (whoosh_noise * 0.14 + sub_w * 0.12)

    # 6. Hair-drop punchy low sub-thud at 308.4s (intensity locks in immediately when hair drops!)
    i0_h = int(308.4 * SR)
    ln_h = min(n - i0_h, int(2.6 * SR))
    if ln_h > 0:
        lt_h = np.arange(ln_h, dtype=np.float32) / SR
        f_h = 34.0 + 56.0 * np.exp(-lt_h * 4.5)
        bed[i0_h:i0_h + ln_h] += 0.28 * np.sin(2 * np.pi * np.cumsum(f_h) / SR) * np.exp(-lt_h * 1.3)

    # 7. Three-phase accelerating Heartbeat:
    # Phase 1 (309.5 - 353.0s): Slow tense buildup starting right as hair appears (interval 0.95s -> 0.78s)
    bt = 309.5
    while bt < 353.0:
        frac = (bt - 309.5) / (353.0 - 309.5)
        add_heartbeat_pulse(bed, bt, 0.14 + 0.08 * frac, n)
        bt += 0.95 - 0.17 * frac

    # Phase 2 (353.2 - 364.3s): Right as Aji pulls hair -> loud rapidly accelerating heartbeat!
    bt = 353.2
    while bt < 364.3:
        frac = (bt - 353.2) / (364.3 - 353.2)
        add_heartbeat_pulse(bed, bt, 0.30 + 0.22 * frac, n)
        bt += 0.62 - 0.35 * (frac ** 0.85)

    # Phase 3 (370.0 - 413.4s): Fast pounding heartbeat through close-up staredown ("Bayangkan..." 398.5-413.4)
    bt = 370.0
    while bt < 413.4:
        frac = (bt - 370.0) / (413.4 - 370.0)
        amp = 0.36 + 0.12 * frac if bt >= 398.0 else 0.28 + 0.08 * frac
        add_heartbeat_pulse(bed, bt, amp, n)
        bt += 0.32

    # Subtle low sub-swell under main ghost reveal (364.6s) + eerie horror braam on staredown close-up (398.5s / 06:39)
    i0 = int(364.6 * SR)
    ln = min(n - i0, int(5.0 * SR))
    if ln > 0:
        lt = np.arange(ln, dtype=np.float32) / SR
        bed[i0:i0 + ln] += 0.16 * np.sin(2 * np.pi * 42.0 * lt) * np.exp(-lt * 0.7)
    add_eerie_horror_braam(bed, 398.5, dur_s=5.8, gain=0.38, n=n, seed=639)

    # 8. Distant Kuntilanak wail/laugh (sayup-sayup) when Aji flees in terror!
    add_kuntilanak_distant(bed, 214.0, 6.5, gain=0.11, n=n, seed=206)   # foreshadowing right as Aji runs back
    add_kuntilanak_distant(bed, 414.5, 10.0, gain=0.22, n=n, seed=379)  # haunting distant wail as Aji flees!

    # 9. Suara ketukan cepat (213.3-230.5s [entire run back until car] and 351.1-428.0s [hair inquiry -> escape])
    add_suara_ketukan_cepat(bed, 213.3, 230.5, gain=0.12, interval=0.24, n=n, rng=rng)
    add_suara_ketukan_cepat(bed, 351.1, 364.4, gain=0.12, interval=0.24, n=n, rng=rng)
    add_suara_ketukan_cepat(bed, 364.4, 369.5, gain=0.09, interval=0.24, n=n, rng=rng)
    add_suara_ketukan_cepat(bed, 369.5, 428.0, gain=0.13, interval=0.24, n=n, rng=rng)

    # 10. Haunting low gamelan/gong resonance on Tamat (443.3s)
    i0 = int(443.3 * SR)
    ln = min(n - i0, int(6.0 * SR))
    if ln > 0:
        lt = np.arange(ln, dtype=np.float32) / SR
        gong = (
            0.6 * np.sin(2 * np.pi * 110.0 * lt)
            + 0.3 * np.sin(2 * np.pi * 165.5 * lt)
            + 0.15 * np.sin(2 * np.pi * 221.3 * lt)
        ) * np.exp(-lt * 0.55) * np.clip(lt * 25.0, 0.0, 1.0)
        bed[i0:i0 + ln] += gong * 0.18

    # Fade out last 1.2s cleanly
    fade_n = int(1.2 * SR)
    bed[-fade_n:] *= np.linspace(1.0, 0.0, fade_n, dtype=np.float32)
    bed = np.clip(bed, -0.95, 0.95)

    bed_wav = os.path.join(BASE_DIR, "sfx_bed.wav")
    wavfile.write(bed_wav, SR, (bed * 32767.0).astype(np.int16))
    print("Generated horror ambience/SFX bed:", bed_wav)
    return bed_wav


def mix_with_vo(bed_wav):
    """Mix VO + horror bed + 5 user-uploaded horror SFX cues, normalized to -14 LUFS / -2 dBFS."""
    vo_mp3 = os.path.join(BASE_DIR, "vo.mp3")
    assets = os.path.join(BASE_DIR, "assets")
    out_m4a = os.path.join(BASE_DIR, "mixed_audio.m4a")

    # (sfx_filename, timestamp_seconds, volume_gain)
    sfx_cues = [
        ("sfx_0.mp3", 194.5, 0.45),  # Aji fades mysteriously into dark bushes
        ("sfx_1.mp3", 213.3, 0.52),  # Aji runs back pale to car (fires immediately at 03:33.3 scene cut)
        ("sfx_1.mp3", 308.4, 0.56),  # SCARY IMPACT: Hair suddenly drops in front of Aji's face (05:08.4 scene cut)!
        ("sfx_1.mp3", 351.1, 0.48),  # "Lalu... rambut apa itu?"
        ("sfx_0.mp3", 353.3, 0.48),  # Transition into accelerating heartbeat as Aji pulls hair!
        ("sfx_0.mp3", 363.2, 0.55),  # Riser leading into reveal
        ("sfx_2.mp3", 364.5, 0.85),  # MAIN JUMPSCARE STING: Close-up Valak-like White Ghost Reveal!
        ("sfx_3.mp3", 382.8, 0.68),  # Full side-profile upside-down white ghost tableau
        ("sfx_2.mp3", 398.5, 0.55),  # Eerie horror braam layer on staredown close-up (06:38.5-06:39)!
        ("sfx_4.mp3", 413.4, 0.55),  # Aji flees pacilingan in terror (+ sayup-sayup kuntilanak)
        ("sfx_4.mp3", 443.2, 0.58),  # Tamat ending dark resonance
    ]

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning", "-i", vo_mp3, "-i", bed_wav]
    fc_parts = [
        f"[0:a]highpass=f=75,apad=whole_dur={TOTAL_DURATION},aformat=channel_layouts=stereo,volume=1.08[vo]",
        "[1:a]aformat=channel_layouts=stereo,volume=0.82[bed]",
    ]
    mix_labels = ["[vo]", "[bed]"]

    for idx, (fname, ts, vol) in enumerate(sfx_cues):
        fpath = os.path.join(assets, fname)
        if os.path.exists(fpath):
            in_idx = len(mix_labels)
            cmd.extend(["-i", fpath])
            ms = int(ts * 1000)
            lbl = f"sfx{idx}"
            fc_parts.append(
                f"[{in_idx}:a]aformat=channel_layouts=stereo,volume={vol},adelay={ms}|{ms}[{lbl}]"
            )
            mix_labels.append(f"[{lbl}]")

    fc_parts.append(
        "".join(mix_labels)
        + f"amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0,"
        + "loudnorm=I=-14.0:LRA=6.0:TP=-2.0,alimiter=limit=0.81:attack=2:release=50:level=disabled[out]"
    )

    cmd.extend([
        "-filter_complex", ";".join(fc_parts),
        "-map", "[out]",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        out_m4a
    ])
    subprocess.run(cmd, check=True)
    print("Mixed VO + ambience +", len(sfx_cues), "horror SFX cues ->", out_m4a)
    return out_m4a


if __name__ == "__main__":
    bed = generate_horror_bed()
    mix_with_vo(bed)
