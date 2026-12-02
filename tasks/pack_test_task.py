"""LOCAL ONLY test: save_agent_pack tile numbering + grid layout on mock grid."""


def run(bot) -> None:
    bot.goto("http://127.0.0.1:8788/challenge.html", read_seconds=1.0)
    from core.free_solver import save_agent_pack
    info = save_agent_pack(bot.page, "packtest")
    print("[pack-test] grid:", info.get("grid"))
    print("[pack-test] tiles:", [(t["n"], round(t["x"]), round(t["y"])) for t in info["tiles"]][:4], "... total", len(info["tiles"]))
    print("[pack-test] prompt:", info["prompt"][:200])
    assert info["grid"] == {"rows": 3, "cols": 3, "count": 9}, f"grid wrong: {info['grid']}"
    assert [t["n"] for t in info["tiles"]] == list(range(1, 10)), "tile numbers wrong"
    print("[pack-test] PASS")
