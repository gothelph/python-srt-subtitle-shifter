import argparse
from dataclasses import dataclass
from pathlib import Path
import re


STAMP = r"[0-9]{2,4}:[0-5][0-9]:[0-5][0-9],[0-9]{3}"
TIMING = re.compile(fr"[ \t]*({STAMP})[ \t]*-->[ \t]*({STAMP})([ \t][^\n]*)?")
LIMIT = 10_000 * 3_600_000


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    suffix: str
    dialogue: str


def milliseconds(stamp: str) -> int:
    hour, minute, second, fraction = map(int, re.split("[:,]", stamp))
    return ((hour * 60 + minute) * 60 + second) * 1000 + fraction


def clock(total: int) -> str:
    hours, remainder = divmod(total, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, fraction = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{fraction:03d}"


def parse(text: str) -> list[Cue]:
    cues = []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n[ \t]*\n", text.strip("\n"))
    for number, block in enumerate(filter(str.strip, blocks), 1):
        lines = block.split("\n")
        if len(lines) < 3 or re.fullmatch(r"[0-9]+", lines[0].strip()) is None:
            raise ValueError(f"блок {number} должен содержать номер, время и реплику")
        timing = TIMING.fullmatch(lines[1])
        if timing is None:
            raise ValueError(f"неверное время в блоке {number}")
        start, end = (milliseconds(stamp) for stamp in timing.groups()[:2])
        if end <= start:
            raise ValueError(f"в блоке {number} конец должен быть позже начала")
        cues.append(Cue(start, end, timing.group(3) or "", "\n".join(lines[2:])))
    return cues


def shift(cues: list[Cue], offset: int) -> tuple[str, int]:
    blocks = []
    skipped = 0
    for cue in cues:
        end = cue.end + offset
        if end <= 0:
            skipped += 1
            continue
        if end >= LIMIT:
            raise ValueError("время результата должно быть меньше 10000 часов")
        start = max(0, cue.start + offset)
        blocks.append(f"{len(blocks) + 1}\n{clock(start)} --> {clock(end)}{cue.suffix}\n{cue.dialogue}")
    return ("\n\n".join(blocks) + "\n" if blocks else ""), skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="Сдвиг временных меток SRT.")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ms", type=int, required=True, help="сдвиг в миллисекундах со знаком")
    args = parser.parse_args()

    try:
        data = args.source.read_bytes()
        cues = parse(data.decode("utf-8-sig"))
        text, skipped = shift(cues, args.ms)
        if b"\r\n" in data:
            text = text.replace("\n", "\r\n")
        encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
        created = False
        try:
            with args.output.open("xb") as output:
                created = True
                output.write(text.encode(encoding))
        except OSError:
            if created:
                args.output.unlink(missing_ok=True)
            raise
    except (OSError, ValueError) as error:
        parser.exit(1, f"Ошибка субтитров — {error}.\n")

    print(f"Записано реплик — {len(cues) - skipped}. Пропущено до нулевой отметки — {skipped}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
