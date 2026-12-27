"""python -m pii_guard FILE [--mode label|mask]   (reads stdin if no FILE)"""
import argparse
import sys

from .core import redact


def main() -> None:
    ap = argparse.ArgumentParser(prog="pii_guard")
    ap.add_argument("file", nargs="?")
    ap.add_argument("--mode", choices=["label", "mask"], default="label")
    args = ap.parse_args()
    text = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    out, findings = redact(text, args.mode)
    sys.stdout.write(out)
    kinds = sorted({f.kind for f in findings})
    print(f"\n[pii_guard] {len(findings)} item(s) redacted: {', '.join(kinds) or 'none'}", file=sys.stderr)


if __name__ == "__main__":
    main()
