"""Pocket TTS Wyoming server that speaks each sentence as soon as Home Assistant has sent it,
with numbers written out in French words.

araa47/wyoming_pocket_tts does not declare streaming input, so Home Assistant waited for the
whole reply, then for the whole audio, before playing anything. Declaring it makes Home
Assistant stream the reply's text in (synthesize-start, -chunk, -stop) and the audio out.
The French model reads digits badly: numbers, times, ordinals, decimals, %, °, € and km
are spelled out first. Names it says wrong are written as said (« Hermes » came out « Herme »).

ponytail: patches the server's handler and info; the image is pinned to the version read
(1.4.11). Check both names still exist before raising the pin.
Self-check: python3 pocket_tts_streaming.py test
"""

import re
import sys

UNITS = (
    "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize"
).split()
TENS = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _below_100(n):
    if n < 17:
        return UNITS[n]
    if n < 20:
        return "dix-" + UNITS[n - 10]
    tens, unit = divmod(n, 10)
    if tens in (7, 9):  # soixante-dix…, quatre-vingt-dix…
        return ("soixante" if tens == 7 else "quatre-vingt") + (
            " et " if n == 71 else "-"
        ) + _below_100(10 + unit)
    if tens == 8:
        return "quatre-vingt" + ("s" if unit == 0 else "-" + UNITS[unit])
    return TENS[tens] + ("" if unit == 0 else " et un" if unit == 1 else "-" + UNITS[unit])


def _no_plural(words):  # « deux cents » but « deux cent mille »
    return re.sub(r"(cent|vingt)s$", r"\1", words)


def number(n):
    if n < 100:
        return _below_100(n)
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        head = "cent" if hundreds == 1 else UNITS[hundreds] + " cent" + ("s" if rest == 0 else "")
        return head + ("" if rest == 0 else " " + _below_100(rest))
    for size, name in ((10**9, "milliard"), (10**6, "million"), (1000, "mille")):
        if n >= size:
            count, rest = divmod(n, size)
            if count >= 1000:  # ponytail: past a thousand billions, read digit by digit
                return " ".join(UNITS[int(d)] for d in str(n))
            if size == 1000:
                head = "mille" if count == 1 else _no_plural(number(count)) + " mille"
            else:
                head = number(count) + " " + name + ("s" if count > 1 else "")
            return head + ("" if rest == 0 else " " + number(rest))


def ordinal(n, feminine=False):
    if n == 1:
        return "première" if feminine else "premier"
    words = _no_plural(number(n))
    words = words[:-1] if words.endswith("e") else words
    words = words + "u" if words.endswith("cinq") else words
    words = words[:-1] + "v" if words.endswith("neuf") else words
    return words + "ième"


def _feminine(words):  # « une heure », « vingt et une heures »
    return re.sub(r"\bun$", "une", words)


def _decimals(digits):  # « 05 » is read « zéro cinq »
    zeros = len(digits) - len(digits.lstrip("0"))
    rest = digits.lstrip("0")
    return " ".join(["zéro"] * zeros + ([number(int(rest))] if rest else []))


def _hours(match):
    hours, minutes = int(match[1]), int(match[2] or 0)
    words = _feminine(number(hours)) + (" heure" if hours < 2 else " heures")
    return words + (" " + number(minutes) if minutes else "")


# Names the model says wrong, written as they are said.
SAID_AS = {r"\bhermes\b": "Hermès"}


def say_numbers(text):
    for name, said in SAID_AS.items():
        text = re.sub(name, said, text, flags=re.IGNORECASE)
    text = re.sub(r"(?<=\d)[   ](?=\d{3}\b)", "", text)  # 15 000 → 15000
    text = re.sub(r"\b(\d{1,2}) ?[hH:] ?(\d{2})\b|\b(\d{1,2}) ?h\b", lambda m: _hours(
        (None, m[1] or m[3], m[2])), text)
    text = re.sub(r"\b(\d+) ?(er|re|ère|e|ème)\b", lambda m: ordinal(
        int(m[1]), m[2] in ("re", "ère")), text)
    for pattern, words in (
        (r" ?%", " pour cent"), (r" ?°C?\b", " degrés"), (r" ?°", " degrés"), (r" ?€", " euros"),
        (r" ?km/h\b", " kilomètres heure"), (r" ?km\b", " kilomètres"),
    ):
        text = re.sub(r"(?<=\d)" + pattern, words, text)
    text = re.sub(r"(?<![\w-])-(?=\d)", "moins ", text)
    text = re.sub(r"(\d+)[,.](\d+)", lambda m: number(int(m[1])) + " virgule " + _decimals(m[2]), text)
    return re.sub(r"\d+", lambda m: number(int(m[0])), text)


if sys.argv[1:] == ["test"]:
    for n, words in {
        0: "zéro", 16: "seize", 17: "dix-sept", 21: "vingt et un", 70: "soixante-dix",
        71: "soixante et onze", 77: "soixante-dix-sept", 80: "quatre-vingts", 81: "quatre-vingt-un",
        91: "quatre-vingt-onze", 99: "quatre-vingt-dix-neuf", 100: "cent", 101: "cent un",
        200: "deux cents", 201: "deux cent un", 1000: "mille", 2026: "deux mille vingt-six",
        80000: "quatre-vingt mille", 200000: "deux cent mille", 1000000: "un million",
        2500000: "deux millions cinq cent mille",
    }.items():
        assert number(n) == words, (n, number(n))
    for text, said in {
        "Il fait 8,5 °C à Paris.": "Il fait huit virgule cinq degrés à Paris.",
        "Rendez-vous à 14h30, pas à 1h.": "Rendez-vous à quatorze heures trente, pas à une heure.",
        "Le 1er janvier, le 21e siècle, la 1re fois.": "Le premier janvier, le vingt et unième siècle, la première fois.",
        "50 % de 15 000 habitants": "cinquante pour cent de quinze mille habitants",
        "Il fera -3° et 8,05 €.": "Il fera moins trois degrés et huit virgule zéro cinq euros.",
        "Vent à 30 km/h, 21 h 05.": "Vent à trente kilomètres heure, vingt et une heures cinq.",
        "Je suis Hermes, HERMES ou Hermès.": "Je suis Hermès, Hermès ou Hermès.",
    }.items():
        assert say_numbers(text) == said, (text, say_numbers(text))
    print("ok")
    sys.exit()

import wyoming_pocket_tts.handler as h  # noqa: E402
from wyoming.tts import (  # noqa: E402
    Synthesize,
    SynthesizeChunk,
    SynthesizeStart,
    SynthesizeStop,
    SynthesizeStopped,
)

SENTENCE_END = re.compile(r"(?<=[.!?…:;])\s+")


class StreamingHandler(h.PocketTTSEventHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._voice = None
        self._text = None  # None outside a text stream

    async def _say(self, text, voice):
        if text.strip():
            await super().handle_event(
                Synthesize(text=say_numbers(text.strip()), voice=voice).event()
            )

    async def handle_event(self, event):
        if SynthesizeStart.is_type(event.type):
            self._voice, self._text = SynthesizeStart.from_event(event).voice, ""
            return True
        if self._text is not None:
            if SynthesizeChunk.is_type(event.type):
                *sentences, self._text = SENTENCE_END.split(
                    self._text + SynthesizeChunk.from_event(event).text
                )
                for sentence in sentences:
                    await self._say(sentence, self._voice)
                return True
            if Synthesize.is_type(event.type):  # the whole text again, for old servers
                return True
            if SynthesizeStop.is_type(event.type):
                await self._say(self._text, self._voice)
                self._text = None
                await self.write_event(SynthesizeStopped().event())
                return True
        if Synthesize.is_type(event.type):  # one-shot request: empty text still gets its (empty) audio
            synthesize = Synthesize.from_event(event)
            text = say_numbers(synthesize.text or "")
            return await super().handle_event(Synthesize(text=text, voice=synthesize.voice).event())
        return await super().handle_event(event)


_get_wyoming_info = h.get_wyoming_info


def get_wyoming_info(*args, **kwargs):
    info = _get_wyoming_info(*args, **kwargs)
    for program in info.tts:
        program.supports_synthesize_streaming = True
    return info


h.PocketTTSEventHandler = StreamingHandler
h.get_wyoming_info = get_wyoming_info

from wyoming_pocket_tts.__main__ import run  # noqa: E402  (imports the patched names)

run()
