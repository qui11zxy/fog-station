"""Host helper for an external meeting. Use a fresh directory for each day."""
import argparse
import time
from referee import Path, load, save, require, valid_text, validate


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    sub = cli.add_subparsers(dest="op", required=True)
    say = sub.add_parser("say")
    say.add_argument("seat", type=int)
    say.add_argument("text")
    vote = sub.add_parser("vote")
    vote.add_argument("seat", type=int)
    vote.add_argument("target", type=int)
    sub.add_parser("submit")
    args = cli.parse_args()
    folder = args.folder
    public = load(folder/"public.json")
    require(public["mode"] == "external" and not (folder/"closed.json").exists()
            and not (folder/"result.json").exists(), "No open external meeting")
    seats = [str(i) for i in public["meeting"]["eligible"]]
    if args.op == "submit":
        votes = {}
        for seat in seats:
            ballot = load(folder/f"ballot-{seat}.json")
            votes[seat] = ballot["vote"]
        result = dict(day=public["day"], votes=votes)
        validate(result, public["day"], seats)
        save(folder/"result.json", result)
        return
    require(str(args.seat) in seats, "Inactive seat")
    if args.op == "say":
        require(valid_text(args.text,160) and args.text.strip() and args.text.isprintable(), "Invalid message")
        save(folder/f"say-{time.time_ns()}-{args.seat}.json", dict(seat=args.seat,text=args.text))
    else:
        require(args.target == 0 or str(args.target) in seats, "Invalid target")
        save(folder/f"ballot-{args.seat}.json", dict(vote=args.target))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        raise SystemExit(str(error))
