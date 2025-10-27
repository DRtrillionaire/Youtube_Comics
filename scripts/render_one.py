#!/usr/bin/env python3
"""
Render a single demo video via the same path as the API:
  python -m scripts.render_one --story "Final Crisis" --kind short

Optional voice controls: --voice --rate --pitch --style
Prints JSON evidence to stdout.
"""
from __future__ import annotations
import argparse
import asyncio
import json

from weekly_api import demo_render, DemoRenderRequest


async def _amain(args):
    req = DemoRenderRequest(
        story=args.story,
        kind=args.kind,
        voice=args.voice,
        rate=args.rate,
        pitch=args.pitch,
        style=args.style,
    )
    res = await demo_render(req)
    print(json.dumps(res, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--story", required=True)
    p.add_argument("--kind", required=True, choices=["short","medium","long"])
    p.add_argument("--voice")
    p.add_argument("--rate")
    p.add_argument("--pitch")
    p.add_argument("--style")
    args = p.parse_args()
    asyncio.run(_amain(args))


if __name__ == "__main__":
    main()
