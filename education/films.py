"""The knowledge base films: one list the template loops over.

The files are static (`static/video/<slug>.mp4` + `<slug>-poster.jpg`): WhiteNoise serves them
with `Range` support, which Safari needs to play a <video> at all, and same-origin keeps them
inside the CSP. Encoding recipe (from the 4K originals): 720p, 25 fps, H.264 high/yuv420p,
AAC 96k, `-map_metadata -1` (no camera metadata on a public page), `+faststart` (playback
starts before the whole file is downloaded). Keep each file under GitHub's 50 MB warning.

Titles and descriptions come from the client's brief (2026-11-30); the films carry burned-in
subtitles, so they need no separate captions track (WCAG 1.2.2).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Film:
    slug: str
    title: str
    emoji: str
    description: str
    duration: str
    width: int = 1280
    height: int = 720

    @property
    def video(self):
        return f"video/{self.slug}.mp4"

    @property
    def poster(self):
        return f"video/{self.slug}-poster.jpg"


FILMS = (
    Film(
        slug="wybor-miejsca",
        title="Wybór odpowiedniego miejsca dla drzewa",
        emoji="🌳",
        description=(
            "Dowiedz się, jak wybrać najlepsze miejsce do posadzenia drzewa. Poznaj znaczenie "
            "nasłonecznienia i odpowiedniego stanowiska, aby zapewnić sadzonce dobre warunki "
            "do wzrostu i rozwoju."
        ),
        duration="ok. 3 min",
    ),
    Film(
        slug="jak-posadzic-drzewo",
        title="Jak prawidłowo posadzić drzewo?",
        emoji="🌱",
        description=(
            "Zobacz, jak krok po kroku posadzić drzewo w dwóch różnych miejscach – dobrze "
            "nasłonecznionym i bardziej zacienionym. Poznaj zasady sadzenia i sprawdź, jak "
            "warunki stanowiska wpływają na rozwój drzewa."
        ),
        duration="ok. 4,5 min",
    ),
    Film(
        slug="pielegnacja-i-aplikacja",
        title="Jak dbać o drzewo i dodać je do aplikacji?",
        emoji="🍃",
        description=(
            "Poznaj podstawowe zasady pielęgnacji drzewa i dowiedz się, jak wspierać jego zdrowy "
            "rozwój. Zobacz również, jak dodać posadzone drzewo do naszej aplikacji, aby móc je "
            "monitorować i obserwować jego wzrost."
        ),
        duration="ok. 2 min",
    ),
)
