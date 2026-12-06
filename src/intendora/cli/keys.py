"""The keys of the AIs and the phones: `connect-ai`, `phones`."""

import json
import sys

from intendora import client
from intendora.cli.common import EXIT_LOCKED, EXIT_REFUSED, HELD_TEXT, _agent_or_stop, _fail, _open_for_commands
from intendora.cli.start import _running_service
from intendora.ops import connections as connections_ops
from intendora.ops.result import error_body


def connect_ai_command(args):
    """Make a private token for an AI and print it once, on its own line. In-process only: the service shows it on the page."""
    actor = _agent_or_stop(args)
    if actor is None:
        return EXIT_REFUSED
    if not args.store:
        print("connect_ai_needs_a_store: name the store folder with --store.", file=sys.stderr)
        return EXIT_REFUSED
    store = _open_for_commands(args)
    if store is None:
        print(HELD_TEXT, file=sys.stderr)
        return EXIT_LOCKED
    try:
        try:
            out = connections_ops.connect_ai(
                store, {"name": args.name, "read_only": args.read_only}, actor=actor, via="cli"
            )
        except Exception as exc:
            return _fail(error_body(exc))
    finally:
        store.close()
    token = out["result"]["token"]
    if args.json:
        print(json.dumps(out["result"]))
        return 0
    print(f"Connected {out['result']['connection']['name']}. Its token is shown once; keep it now:", file=sys.stderr)
    print(token)
    return 0


def _phone_line(row):
    return f"{row['id']}  {row['label']}  signed in {row['signed_in_at'][:10]}, last used {row['last_used_at'][:10]}"


def phones_command(args):
    """`phones`: list the phones signed in, or sign one (`--sign-out ID`) or all of them (`--sign-out-all`) out.

    With the service running it goes through the service's own local API (it holds the sessions); otherwise it works on the sign-in
    folder as it is, and never sweeps a record away.
    """
    from intendora import home as home_mod
    from intendora.signin import phone_page

    folder = home_mod.data_home()
    asked = {"all": True} if args.sign_out_all else {"id": args.sign_out} if args.sign_out else None
    running = None if args.demo else _running_service(folder)
    if running is not None:
        url = f"http://127.0.0.1:{running}"
        try:
            if asked is None:
                status, out = client.request(url, "GET", "/api/phones")
            else:
                status, out = client.request(url, "POST", "/api/phones/sign-out", asked)
        except client.NotAnswering as e:
            print(f"Intendora did not answer: {e}", file=sys.stderr)
            return EXIT_REFUSED
        if not out.get("ok"):
            error = out.get("error", {})
            print(f"{error.get('rule', 'something_went_wrong')}: {error.get('message', '')}", file=sys.stderr)
            return EXIT_REFUSED
        rows, signed_out = out.get("phones", []), out.get("signed_out")
    else:
        keeper = phone_page.folder_phones(folder / ("signin-demo-store" if args.demo else "signin-store"))
        rows, signed_out = [], None
        if asked is None:
            if keeper is not None:
                import asyncio

                rows = phone_page.listing_rows(asyncio.run(keeper.listing()))
        else:
            import asyncio

            if asked.get("all"):
                signed_out = asyncio.run(keeper.revoke_all()) if keeper is not None else 0
            elif keeper is not None and asyncio.run(keeper.revoke(asked["id"])):
                signed_out = 1
            else:
                print(f"no_such_phone: No phone '{asked['id']}' is signed in.", file=sys.stderr)
                return EXIT_REFUSED
    if asked is None:
        print("\n".join(_phone_line(r) for r in rows) if rows else "No phone is signed in.")
    elif asked.get("all"):
        print(f"Signed out {signed_out} phone{'' if signed_out == 1 else 's'}.")
    else:
        print(f"Signed out {asked['id']}.")
    return 0
