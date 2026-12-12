#!/usr/bin/env python3
"""WCAG contrast for colour pairs. Exit 0: all pass, 1: a pair fails, 2: bad input.

Usage: contrast.py [--bg COLOR] FG:BG[:text|large|nontext] ...

COLOR is 3, 4, 6 or 8 digit hex (# optional, alpha last) or rgb()/rgba().
Each pair is judged by its kind (default text, the strictest). A translucent
foreground is composited over the pair's background; a translucent background
needs --bg, the opaque colour behind it.
"""

import argparse
import math
import re
import sys


THRESHOLDS = {"text": 4.5, "large": 3.0, "nontext": 3.0}


def parse(value):
    """Return (red, green, blue, alpha) with channels 0-255 and alpha 0-1."""
    text = value.strip().lower()
    function = re.fullmatch(r"rgba?\((.*)\)", text)
    if function:
        parts = [part for part in re.split(r"[\s,/]+", function.group(1)) if part]
        if len(parts) not in (3, 4):
            raise ValueError(f"not a colour: {value}")
        channels = [float(p[:-1]) * 2.55 if p.endswith("%") else float(p) for p in parts[:3]]
        alpha = parts[3] if len(parts) == 4 else "1"
        alpha = float(alpha[:-1]) / 100 if alpha.endswith("%") else float(alpha)
    else:
        digits = text.removeprefix("#")
        if len(digits) not in (3, 4, 6, 8) or not re.fullmatch(r"[0-9a-f]+", digits):
            raise ValueError(f"not a colour: {value}")
        if len(digits) < 6:
            digits = "".join(digit * 2 for digit in digits)
        channels = [int(digits[i:i + 2], 16) for i in (0, 2, 4)]
        alpha = int(digits[6:], 16) / 255 if len(digits) == 8 else 1.0
    if not all(0 <= c <= 255 for c in channels) or not 0 <= alpha <= 1:
        raise ValueError(f"out of range: {value}")
    return (*channels, alpha)


def over(top, bottom):
    """Composite a colour over an opaque one."""
    alpha = top[3]
    return (*(t * alpha + b * (1 - alpha) for t, b in zip(top[:3], bottom[:3])), 1.0)


def luminance(colour):
    linear = []
    for channel in colour[:3]:
        c = channel / 255
        linear.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(foreground, background):
    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def judge(pair, base):
    """Return (line to print, passed) for one FG:BG[:kind] argument."""
    fields = pair.split(":")
    if len(fields) == 2:
        fields.append("text")
    if len(fields) != 3 or fields[2] not in THRESHOLDS:
        raise ValueError(f"expected FG:BG[:text|large|nontext], got: {pair}")
    foreground, background, kind = parse(fields[0]), parse(fields[1]), fields[2]
    if background[3] < 1:
        if base is None:
            raise ValueError(f"translucent background in {pair}: pass --bg with the colour behind it")
        background = over(background, base)
    ratio = contrast(over(foreground, background), background)
    # Compare the unrounded ratio; cut, never round up, what is printed.
    shown = math.floor(ratio * 1000 + 1e-9) / 1000
    verdicts = "  ".join(f"{name} {'PASS' if ratio >= limit else 'FAIL'}"
                         for name, limit in THRESHOLDS.items())
    passed = ratio >= THRESHOLDS[kind]
    return f"{pair}  {shown:.3f}:1  {verdicts}  -> {kind} {'PASS' if passed else 'FAIL'}", passed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pairs", nargs="+", metavar="FG:BG[:KIND]")
    parser.add_argument("--bg", help="opaque colour behind translucent backgrounds")
    arguments = parser.parse_args(argv)
    try:
        base = parse(arguments.bg) if arguments.bg else None
        if base and base[3] < 1:
            raise ValueError("--bg must be opaque")
        results = [judge(pair, base) for pair in arguments.pairs]
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    for line, _ in results:
        print(line)
    return 0 if all(passed for _, passed in results) else 1


if __name__ == "__main__":
    sys.exit(main())
