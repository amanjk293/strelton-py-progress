import asyncio

import strelton


async def work() -> None:
    with strelton.start_span(name="work", op="function"):
        await asyncio.sleep(0)


async def main() -> None:
    strelton.init(dsn="https://bra_test_" + "f" * 24 + "@localhost/1", dry_run=True)
    with strelton.start_span(name="main", op="function"):
        await work()
    strelton.flush(1.0)


asyncio.run(main())
