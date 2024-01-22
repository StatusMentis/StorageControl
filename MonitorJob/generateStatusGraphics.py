import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

from typing import Dict
from sharedSummaryClasses import PoolSummary


def genUsageDonutCharts(outputDir: str, poolInfo: Dict[str, PoolSummary]):
    for summary in poolInfo.values():
        usageBreakdown = [summary.avail, summary.refer, summary.used - summary.refer]

        labels = ["Available\n" + convertDataQuantityToString(usageBreakdown[0]),
                  "Referenced\n" + convertDataQuantityToString(usageBreakdown[1]),
                  "Snapshots\n" + convertDataQuantityToString(usageBreakdown[2])]
        colors = ['#7edb6e', '#6eb5db', '#dbaa6e']
        expansion = [0.05, 0.05, 0.05]

        
        if usageBreakdown[2] < 1000000:
            usageBreakdown = usageBreakdown[:-1]
            labels = labels[:-1]
            colors = colors[:-1]
            expansion = expansion[:-1]

        ax = plt.subplot()
        wedges, _ = plt.pie(usageBreakdown, colors=colors,
                                wedgeprops={"width": 0.4, "linewidth": 3, "edgecolor":"white"}) 

        bbox_props = dict(boxstyle="square,pad=0.3", fc="w", ec="k", lw=0.72)
        kw = dict(arrowprops=dict(arrowstyle="-"),
                bbox=bbox_props, zorder=0, va="center")
        for i, p in enumerate(wedges):
            ang = (p.theta2 - p.theta1)/2. + p.theta1
            y = np.sin(np.deg2rad(ang))
            x = np.cos(np.deg2rad(ang))
            horizontalalignment = {-1: "right", 1: "left"}[int(np.sign(x))]
            connectionstyle = f"angle,angleA=0,angleB={ang}"
            kw["arrowprops"].update({"connectionstyle": connectionstyle})
            ax.annotate(labels[i], xy=(x, y), xytext=(1.55*np.sign(x), 1.6*y),
                        horizontalalignment="center", **kw)

        ax.annotate(summary.name, xy=(0, 0), xytext=(0, -0.02),
                        horizontalalignment="center", fontsize=16)
        plt.tight_layout()
        # Setting transparent=true does not affect edge colors and inside textboxes
        # Must Manually map white to transparent
        plt.savefig(outputDir + "/usageGraph" + summary.name + ".png", format="png")
        plt.cla()
        mapImageColorToTransparent(outputDir + "/usageGraph" + summary.name + ".png", [255, 255, 255])

def convertDataQuantityToString(quantity: int) -> str:
    if quantity > 1000000000000:
        return "{:.1f}T".format(quantity / 1000000000000.0)
    if quantity > 1000000000:
        return "{:.1f}G".format(quantity / 1000000000.0)
    if quantity > 1000000:
        return "{:.1f}M".format(quantity / 1000000.0)
    if quantity > 1000:
        return "{:.1f}K".format(quantity / 1000.0)
    return str(quantity) + "B"

def mapImageColorToTransparent(imagePath, targetColor):
    image = np.asarray(Image.open(imagePath).convert("RGBA"))
    image[:, :, 3] = (255 * (image[:, :, :3] < 210).any(axis=2)).astype(np.uint8)
    image_transparent = Image.fromarray(image)
    image_transparent.save(imagePath, "PNG")
