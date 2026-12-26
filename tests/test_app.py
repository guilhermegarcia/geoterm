import asyncio
import gc

from geoterm.app import GeoTermApp
from geoterm.store import Progress


def test_footer_lets_go_of_its_old_keys(tmp_path):
    """Textual's own Footer keeps every key it ever showed (footer.py)."""
    def alive():
        gc.collect()
        return sum(type(o).__name__ == "FooterKey" for o in gc.get_objects())

    async def run():
        app = GeoTermApp(Progress(tmp_path / "progress.json"))
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.3)
            before = alive()
            for _ in range(20):
                app.refresh_bindings()
                await pilot.pause(0.05)
            assert 0 < alive() <= before + len(app.screen.query("FooterKey"))

    asyncio.run(run())
