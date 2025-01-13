
from dataclasses import dataclass
from typing import List


@dataclass
class Theme:
    name: str
    chartTextColor: str
    usageAvailColor: str
    usageRefColor: str
    usageSnapColor: str
    usageChartBorderColor: str

    def getThemeByName(name: str):
        for theme in themes:
            if theme.name == name:
                return theme
        return None


themes: List[Theme] = [
    Theme('light', '#000', '#7edb6e', '#6eb5db', '#dbaa6e', '#FFF'),
    Theme('dark', '#FFF', '#54b543', '#2e83b0', '#b37a34', '#000'),
]