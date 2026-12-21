#!/usr/bin/env python3
"""Generate crystal-clear studio Japanese MP3 audio (Nanami & Keita Neural) for Study Tools."""
import asyncio
import json
import os
import subprocess
import tempfile
import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO_DIR = os.path.join(ROOT, "audio", "ja")
VOCAB_PATH = os.path.join(ROOT, "data", "japanese-vocab.json")

VOICES = {
    "nanami": "ja-JP-NanamiNeural",
    "keita": "ja-JP-KeitaNeural",
}

KANA_ITEMS = [
    # Seion (46)
    ("a", "a", "あ"), ("a", "i", "い"), ("a", "u", "う"), ("a", "e", "え"), ("a", "o", "お"),
    ("ka", "ka", "か"), ("ka", "ki", "き"), ("ka", "ku", "く"), ("ka", "ke", "け"), ("ka", "ko", "こ"),
    ("sa", "sa", "さ"), ("sa", "shi", "し"), ("sa", "su", "す"), ("sa", "se", "せ"), ("sa", "so", "そ"),
    ("ta", "ta", "た"), ("ta", "chi", "ち"), ("ta", "tsu", "つ"), ("ta", "te", "て"), ("ta", "to", "と"),
    ("na", "na", "な"), ("na", "ni", "に"), ("na", "nu", "ぬ"), ("na", "ne", "ね"), ("na", "no", "の"),
    ("ha", "ha", "ハ"), ("ha", "hi", "ひ"), ("ha", "fu", "ふ"), ("ha", "he", "ヘ"), ("ha", "ho", "ほ"),
    ("ma", "ma", "ま"), ("ma", "mi", "み"), ("ma", "mu", "む"), ("ma", "me", "め"), ("ma", "mo", "も"),
    ("ya", "ya", "や"), ("ya", "yu", "ゆ"), ("ya", "yo", "よ"),
    ("ra", "ra", "ら"), ("ra", "ri", "り"), ("ra", "ru", "る"), ("ra", "re", "れ"), ("ra", "ro", "ろ"),
    ("wa", "wa", "わ"), ("wa", "wo", "を"), ("wa", "n", "ん"),
    # Dakuon & Handakuon (25)
    ("ga", "ga", "が"), ("ga", "gi", "ぎ"), ("ga", "gu", "ぐ"), ("ga", "ge", "げ"), ("ga", "go", "ご"),
    ("za", "za", "ざ"), ("za", "ji", "じ"), ("za", "zu", "ず"), ("za", "ze", "ぜ"), ("za", "zo", "ぞ"),
    ("da", "da", "だ"), ("da", "ji", "ぢ"), ("da", "zu", "づ"), ("da", "de", "で"), ("da", "do", "ど"),
    ("ba", "ba", "ば"), ("ba", "bi", "び"), ("ba", "bu", "ぶ"), ("ba", "be", "べ"), ("ba", "bo", "ぼ"),
    ("pa", "pa", "ぱ"), ("pa", "pi", "ぴ"), ("pa", "pu", "ぷ"), ("pa", "pe", "ぺ"), ("pa", "po", "ぽ"),
    # Yoon (33)
    ("kya", "kya", "きゃ"), ("kya", "kyu", "きゅ"), ("kya", "kyo", "きょ"),
    ("sha", "sha", "しゃ"), ("sha", "shu", "しゅ"), ("sha", "sho", "しょ"),
    ("cha", "cha", "ちゃ"), ("cha", "chu", "ちゅ"), ("cha", "cho", "ちょ"),
    ("nya", "nya", "にゃ"), ("nya", "nyu", "にゅ"), ("nya", "nyo", "にょ"),
    ("hya", "hya", "ひゃ"), ("hya", "hyu", "ひゅ"), ("hya", "hyo", "ひょ"),
    ("mya", "mya", "みゃ"), ("mya", "myu", "みゅ"), ("mya", "myo", "みょ"),
    ("rya", "rya", "りゃ"), ("rya", "ryu", "りゅ"), ("rya", "ryo", "りょ"),
    ("gya", "gya", "ぎゃ"), ("gya", "gyu", "ぎゅ"), ("gya", "gyo", "ぎょ"),
    ("ja", "ja", "じゃ"), ("ja", "ju", "じゅ"), ("ja", "jo", "じょ"),
    ("bya", "bya", "びゃ"), ("bya", "byu", "びゅ"), ("bya", "byo", "びょ"),
    ("pya", "pya", "ぴゃ"), ("pya", "pyu", "ぴゅ"), ("pya", "pyo", "ぴょ"),
]


async def synth_one(sem, text, voice_name, rate, out_mp3):
    if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 800:
        return "skip"
    os.makedirs(os.path.dirname(out_mp3), exist_ok=True)
    async with sem:
        for attempt in range(4):
            tmp_raw = out_mp3 + ".raw.mp3"
            try:
                comm = edge_tts.Communicate(text, voice_name, rate=rate)
                await comm.save(tmp_raw)
                # Trim dead silence and add crisp 50ms lead + 140ms tail padding so Bluetooth/iOS never clips
                af = (
                    "silenceremove=start_periods=1:start_threshold=-46dB:detection=peak,"
                    "areverse,"
                    "silenceremove=start_periods=1:start_threshold=-46dB:detection=peak,"
                    "areverse,"
                    "adelay=50:all=1,"
                    "apad=pad_dur=0.14"
                )
                tmp_wav = out_mp3 + ".wav"
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", tmp_raw, "-af", af, "-ar", "24000", "-ac", "1", tmp_wav],
                    check=True,
                )
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", tmp_wav, "-ar", "24000", "-ac", "1", "-b:a", "48k", out_mp3],
                    check=True,
                )
                os.remove(tmp_wav)
                os.remove(tmp_raw)
                return "ok"
            except Exception as e:
                for p in (tmp_raw, out_mp3 + ".wav"):
                    if os.path.exists(p):
                        os.remove(p)
                if attempt == 3:
                    raise RuntimeError(f"Failed {out_mp3} ({text}): {e}")
                await asyncio.sleep(0.8 * (attempt + 1))


async def main():
    with open(VOCAB_PATH, "r", encoding="utf-8") as f:
        vocab_words = json.load(f).get("words", [])

    sem = asyncio.Semaphore(8)
    tasks = []

    for vkey, vname in VOICES.items():
        # All 104 kana (measured -18% teaching rate for crystal-clear single syllables)
        for row_id, rom, text in KANA_ITEMS:
            out = os.path.join(AUDIO_DIR, vkey, "kana", f"{row_id}_{rom}.mp3")
            tasks.append(synth_one(sem, text, vname, "-18%", out))

        # All vocab words & example sentences (-10% natural textbook rate)
        for w in vocab_words:
            wid = w["id"]
            word_txt = w.get("kanji") or w.get("kana")
            out_w = os.path.join(AUDIO_DIR, vkey, "vocab", f"{wid}.mp3")
            tasks.append(synth_one(sem, word_txt, vname, "-10%", out_w))
            if w.get("example"):
                out_ex = os.path.join(AUDIO_DIR, vkey, "vocab", f"{wid}-ex.mp3")
                tasks.append(synth_one(sem, w["example"], vname, "-8%", out_ex))

    results = await asyncio.gather(*tasks)
    ok = results.count("ok")
    skip = results.count("skip")
    print(f"Done! Generated: {ok}, Skipped: {skip}, Total tasks: {len(tasks)}")


if __name__ == "__main__":
    asyncio.run(main())
